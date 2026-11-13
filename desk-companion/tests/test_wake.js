const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const script=fs.readFileSync(path.join(__dirname,'../web/app/wake.js'),'utf8');
const tick=()=>new Promise(setImmediate);
function harness(options={}) {
  const element=()=>({listeners:{},setAttribute(k,v){this[k]=v;},addEventListener(k,v){this.listeners[k]=v;}});
  const window=element(),document={...element(),hidden:false},button=element(),label=element();
  const timers=new Map(),stats={posts:0,commands:0,listens:0,cancels:0,stops:0};let timerId=0,now=0;
  const track={...element(),stop(){stats.stops++;}},stream={active:true,getTracks:()=>[track]};
  const context={sampleRate:48000,audioWorklet:{async addModule(){}},createMediaStreamSource:()=>({connect(){},disconnect(){}}),createGain:()=>({gain:{value:1},connect(){},disconnect(){}})};
  window.AudioWorkletNode=class{constructor(){this.port={close(){}};}connect(){}disconnect(){}};
  window.isSecureContext=true;
  vm.runInNewContext(script,{window,document,Blob,AbortController,performance:{now:()=>now},
    navigator:{mediaDevices:{getUserMedia:()=>options.microphone ? options.microphone(stream) : Promise.resolve(stream)}},
    setTimeout(fn,delay){timers.set(++timerId,{fn,delay});return timerId;},clearTimeout(id){timers.delete(id);},
    async fetch(url,args){stats.posts++;stats.lastPCM=args.body;if(options.lookup)return options.lookup(args);if(options.failure)throw new Error();return {ok:true,json:async()=>({detected:options.detected!==false,has_command:Boolean(options.hasCommand)})};}
  });
  const listener=new window.ShiroWake.WakeListener({button,label,activate:async()=>context,isBusy:()=>Boolean(options.busy),
    onListening(){stats.listens++;options.busy=true;},
    async onCommand(blob){stats.commands++;stats.command=blob;if(options.command)await options.command();options.busy=false;},
    onCancel(){stats.cancels++;options.busy=false;}});
  return {...window.ShiroWake,listener,button,label,document,window,stats,timers,options,track,
    frame(value=.1){now+=100;listener.receive(new Float32Array(1600).fill(value));},
    timer(delay){[...timers.values()].find(t=>t.delay===delay).fn();},advance(ms){now+=ms;}};
}
(async()=>{
  const app=harness();assert.equal(app.stats.posts,0);await app.listener.start();
  assert.equal(app.button['aria-pressed'],'true');
  for(let i=0;i<15;i++)app.frame();await tick();assert.equal(app.stats.listens,1);assert.equal(app.stats.commands,0);
  app.frame();for(let i=0;i<13;i++)app.frame(0);await tick();assert.equal(app.stats.commands,1,'Submit instruction after a pause');
  const audio=await app.stats.command.arrayBuffer(),view=new DataView(audio);
  assert.equal(String.fromCharCode(...new Uint8Array(audio,0,4)),'RIFF');assert.equal(view.getUint32(24,true),16000);
  assert.ok(audio.byteLength>48000,'Retain wake window and immediate instruction, not just later audio');
  assert.equal(app.listener.mode,'watching');app.listener.stop();assert.equal(app.stats.stops,1);assert.equal(app.listener.ring.length,0);
  const quiet=harness();await quiet.listener.start();for(let i=0;i<40;i++)quiet.frame(0);await tick();assert.equal(quiet.stats.posts,0,'Silence never needs transcription');
  const normal=harness({detected:false});await normal.listener.start();for(let i=0;i<15;i++)normal.frame();await tick();assert.equal(normal.stats.listens,0);
  const busy=harness();await busy.listener.start();busy.options.busy=true;for(let i=0;i<20;i++)busy.frame();await tick();assert.equal(busy.stats.posts,0,'Ignore Shiro replies, greetings, and manual recordings');
  const waiting=harness();await waiting.listener.start();for(let i=0;i<15;i++)waiting.frame();await tick();waiting.timer(8000);assert.equal(waiting.stats.commands,0);assert.equal(waiting.stats.cancels,1);
  const combined=harness({hasCommand:true});await combined.listener.start();for(let i=0;i<15;i++)combined.frame();await tick();for(let i=0;i<13;i++)combined.frame(0);await tick();assert.equal(combined.stats.commands,1,'A command in the wake window is preserved');
  const hidden=harness();await hidden.listener.start();for(let i=0;i<15;i++)hidden.frame();await tick();hidden.document.hidden=true;hidden.document.listeners.visibilitychange();assert.equal(hidden.listener.mode,'off');assert.equal(hidden.stats.commands,0);assert.equal(hidden.stats.cancels,1);
  const denied=harness({microphone:async()=>{throw Object.assign(new Error(),{name:'NotAllowedError'});}});await denied.listener.start();assert.match(denied.label.textContent,/Microphone denied/);
  let allow;
  const cancelled=harness({microphone:stream=>new Promise(resolve=>{allow=()=>resolve(stream);})});const permission=cancelled.listener.start();await tick();cancelled.listener.stop();allow();await permission;assert.equal(cancelled.stats.stops,1);assert.equal(cancelled.listener.mode,'off');
  let resolveLookup;
  const late=harness({lookup:()=>new Promise(resolve=>{resolveLookup=()=>resolve({ok:true,json:async()=>({detected:true})});})});await late.listener.start();for(let i=0;i<15;i++)late.frame();late.listener.stop();resolveLookup();await tick();assert.equal(late.stats.listens,0,'Late wake result cannot reactivate a stopped mic');
  const failed=harness({failure:true});await failed.listener.start();for(let i=0;i<15;i++)failed.frame();await tick();assert.match(failed.label.textContent,/retrying/);assert.equal(failed.stats.commands,0);
  const resampled=app.downsample(new Float32Array(4800).fill(.25),48000);assert.equal(resampled.length,1600);assert.equal(resampled[0],.25);
  const encoded=new DataView(app.pcm(new Float32Array([-2,0,2])));assert.equal(encoded.getInt16(0,true),-32767);assert.equal(encoded.getInt16(4,true),32767);
  let Processor;const packets=[];
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../web/app/wake-worklet.js'),'utf8'),{sampleRate:48000,AudioWorkletProcessor:class{constructor(){this.port={postMessage:block=>packets.push(block)};}},registerProcessor:(_,Class)=>{Processor=Class;}});
  const processor=new Processor();for(let i=0;i<38;i++)processor.process([[new Float32Array(128).fill(.2)]]);
  assert.equal(packets.length,1);assert.equal(packets[0].length,4800);
  console.log('PASS wake activation, speech/silence submission, same-breath command, passive privacy, busy suppression, cancellation, permissions, errors and PCM worklet');
})().catch(error=>{console.error(error);process.exitCode=1;});
