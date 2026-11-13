const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '../web/index.html'), 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];

function harness(options = {}) {
  function element() {
    return {
      listeners:{}, dataset:{}, hidden:true, children:[], classList:{add(){}, remove(){}, toggle(){}},
      replaceChildren(){this.children=[];}, append(child){this.children.push(child);},
      get childElementCount(){return this.children.length;},
      setAttribute(name,value){this[name]=value;},
      addEventListener(type,handler){this.listeners[type]=handler;}
    };
  }
  const nodes = Object.fromEntries(['face','talk','status','reply','hint','replay','fallback-dot','sources','wake-toggle','wake-status'].map(id=>['#'+id,element()]));
  const stats = {uploads:0,recordings:0,stops:0,wakes:0};
  const timers = new Map(); let timerId=0, releaseWake;
  const stream = {getTracks:()=>[{stop(){stats.stops++;}}]};
  class AudioContext {
    resume(){return options.resume ? options.resume() : Promise.resolve();}
    async decodeAudioData(){return {};}
    createBufferSource(){return {connect(){},start(){queueMicrotask(()=>this.onended());}};}
  }
  class MediaRecorder {
    static isTypeSupported(){return true;}
    constructor(_,opts){this.mimeType=opts.mimeType;}
    start(){this.state='recording';stats.recordings++;}
    stop(){this.state='inactive';this.ondataavailable({data:new Blob(['sample'])});this.onstop();}
  }
  const window={...element(),AudioContext,MediaRecorder,isSecureContext:true};
  if (options.wakePlugin) window.ShiroWake={WakeListener:class{constructor(config){stats.wakeConfig=config;}}};
  const document={...element(),visibilityState:'visible',hidden:false,querySelector:id=>nodes[id],createElement:()=>element()};
  const navigator={
    standalone:Boolean(options.standalone),
    mediaDevices:{getUserMedia:()=>options.microphone ? options.microphone(stream) : Promise.resolve(stream)},
    wakeLock:{async request(){stats.wakes++;return {addEventListener(_,handler){releaseWake=handler;}};}}
  };
  vm.runInNewContext(script,{
    window,document,navigator,MediaRecorder,Blob,FormData,AbortController,Date,URL,
    setTimeout(fn,delay){timers.set(++timerId,{fn,delay});return timerId;},
    clearTimeout(id){timers.delete(id);},
    async fetch(url,args){
      if(url==='/api/talk'){
        stats.uploads++;
        stats.wakeTriggered=args.body.get('wake_triggered');stats.audioName=args.body.get('audio').name;
        return {ok:true,async json(){return {reply:'Great news!',mood:'happy',provider:'Claude',audio_url:'/static/reply.mp3',sources:options.sources||[]};}};
      }
      return {ok:true,async arrayBuffer(){return new ArrayBuffer(1);}};
    }
  });
  return {nodes,window,document,stats,timers,options,releaseWake:()=>releaseWake()};
}
const tick=()=>new Promise(setImmediate);
const click=h=>h.nodes['#face'].listeners.click({detail:1});
function touch(h){h.nodes['#face'].listeners.touchend({preventDefault(){}});h.window.listeners.touchend();}

(async()=>{
  const app=harness({standalone:true});await tick();
  assert.equal(app.stats.wakes,1,'Home Screen app requests a wake lock on launch');
  app.window.listeners.pageshow();await tick();assert.equal(app.stats.wakes,1,'No duplicate held lock');
  app.releaseWake();app.window.listeners.pageshow();await tick();
  assert.equal(app.stats.wakes,2,'Foreground return reacquires a released lock');

  const tap=harness();
  touch(tap);await tick();
  assert.equal(tap.stats.recordings,1);
  assert.equal(tap.nodes['#face'].dataset.state,'listening');
  assert.equal(tap.nodes['#face']['aria-pressed'],'true');
  click(tap);await tick(); // A synthetic mouse click following touch must not send.
  assert.equal(tap.stats.uploads,0);
  touch(tap);await tick();
  assert.equal(tap.stats.uploads,1);
  assert.equal(tap.nodes['#status'].textContent,'Tap face to speak · Happy');
  assert.equal(tap.nodes['#face']['aria-pressed'],'false');
  assert.match(tap.nodes['#face']['aria-label'],/happy cat face/);

  const mouse=harness();click(mouse);await tick();mouse.window.listeners.mouseup();
  assert.equal(mouse.stats.uploads,0);click(mouse);await tick();assert.equal(mouse.stats.uploads,1);

  const hold=harness();hold.nodes['#talk'].listeners.mousedown({button:0,preventDefault(){}});await tick();
  hold.window.listeners.mouseup();await tick();assert.equal(hold.stats.uploads,1);

  let allow;
  const permission=harness({microphone:stream=>new Promise(resolve=>{allow=()=>resolve(stream);})});
  click(permission);permission.window.listeners.blur();allow();await tick();
  assert.equal(permission.nodes['#face'].dataset.state,'listening');
  permission.document.hidden=true;permission.document.listeners.visibilitychange();await tick();
  assert.equal(permission.stats.uploads,0);assert.equal(permission.stats.stops,1);

  let resolveMic;
  const cancelled=harness({microphone:stream=>new Promise(resolve=>{resolveMic=()=>resolve(stream);})});
  click(cancelled);click(cancelled);resolveMic();await tick();
  assert.equal(cancelled.stats.recordings,0);assert.equal(cancelled.stats.uploads,0);

  const denied=harness({microphone:async()=>{throw Object.assign(new Error(),{name:'NotAllowedError'});}});
  click(denied);await tick();assert.match(denied.nodes['#status'].textContent,/Allow microphone/);

  const limit=harness();click(limit);await tick();
  [...limit.timers.values()].find(timer=>timer.delay===30000).fn();await tick();assert.equal(limit.stats.uploads,1);

  const stalled=harness({resume:()=>new Promise(()=>{})});click(stalled);await tick();click(stalled);await tick();
  assert.equal(stalled.stats.wakes>0,true);
  for(const timer of [...stalled.timers.values()])if(timer.delay===3000)timer.fn();
  await tick();assert.equal(stalled.nodes['#replay'].hidden,false);
  assert.match(stalled.nodes['#status'].textContent,/Tap my face to hear/);
  stalled.options.resume=()=>Promise.resolve();click(stalled);await tick();
  assert.equal(stalled.nodes['#replay'].hidden,true);assert.equal(stalled.stats.uploads,1);
  const cited=harness({sources:[{title:'Price history',url:'https://example.com/history'},{title:'Unsafe',url:'javascript:alert(1)'}]});
  click(cited);await tick();click(cited);await tick();
  assert.equal(cited.nodes['#sources'].hidden,false);
  assert.equal(cited.nodes['#sources'].children.length,1);
  assert.equal(cited.nodes['#sources'].children[0].textContent,'Price history');
  const handsFree=harness({wakePlugin:true});
  handsFree.stats.wakeConfig.onListening();
  assert.equal(handsFree.nodes['#face'].dataset.state,'listening');
  assert.equal(handsFree.nodes['#talk'].disabled,true);
  await handsFree.stats.wakeConfig.activate();
  await handsFree.stats.wakeConfig.onCommand(new Blob(['wav'],{type:'audio/wav'}));
  assert.equal(handsFree.stats.uploads,1);
  assert.equal(handsFree.stats.wakeTriggered,'true');
  assert.equal(handsFree.stats.audioName,'speech.wav');
  assert.equal(handsFree.nodes['#talk'].disabled,false);
  handsFree.stats.wakeConfig.onListening();handsFree.stats.wakeConfig.onCancel();
  assert.equal(handsFree.nodes['#face'].dataset.state,'idle');
  console.log('PASS tap-to-start/send, touch deduplication, hold control, permission/cancel, duration limit and face replay');
})().catch(error=>{console.error(error);process.exitCode=1;});
