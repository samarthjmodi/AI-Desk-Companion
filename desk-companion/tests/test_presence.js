const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const script = fs.readFileSync(path.join(__dirname,'../web/app/presence.js'),'utf8');
const tick = () => new Promise(setImmediate);
const vector = (slot) => Array.from({length:128},(_,i) => i === slot ? 1 : 0);

function harness(options={}) {
  const el = () => ({listeners:{},hidden:true,setAttribute(k,v){this[k]=v;},addEventListener(k,v){this.listeners[k]=v;}});
  const window=el(),document={...el(),hidden:false};
  const button=el(),label=el(),video={...el(),videoWidth:320,videoHeight:240,play:async()=>{}};
  const canvas={width:0,height:0,getContext:()=>({drawImage(){}}),toBlob:cb=>cb(new Blob(['jpeg'],{type:'image/jpeg'}))};
  const stats={stops:0,greetings:0,uploads:0}, timers=new Map(); let timer=0, now=0;
  const track={...el(),stop(){stats.stops++;}};
  const stream={getTracks:()=>[track],getVideoTracks:()=>[track]};
  window.isSecureContext=true;
  vm.runInNewContext(script,{
    window,document,Blob,AbortController,performance:{now:()=>now},
    navigator:{mediaDevices:{getUserMedia:()=>options.camera ? options.camera(stream) : Promise.resolve(stream)}},
    setTimeout(fn,delay){timers.set(++timer,{fn,delay});return timer;},clearTimeout(id){timers.delete(id);},
    fetch:async()=>{stats.uploads++;if(options.failure)throw new Error();return {ok:true,json:async()=>({present:options.present!==false,faces:options.present===false ? [] : (options.faces || [vector(0)])})};}
  });
  const gate=new window.VidurPresence.PresenceGate();
  const camera=new window.VidurPresence.PresenceCamera({button,label,video,canvas,isBusy:()=>Boolean(options.busy),greet:async active=>{if(active())stats.greetings++;},activate:async()=>{}});
  return {VisitorGreetings:window.VidurPresence.VisitorGreetings,FaceTracker:window.VidurPresence.FaceTracker,gate,camera,window,document,button,label,video,canvas,stats,timers,track,options,
    async poll(time){now=time;const entry=[...timers.entries()].find(([,t])=>t.delay===1000);assert.ok(entry);timers.delete(entry[0]);entry[1].fn();await tick();}};
}
(async()=>{
  const {gate}=harness();
  assert.equal(gate.observe(true,0,true),false);
  assert.equal(gate.observe(true,1000,true),true,'Two samples greet on arrival');
  assert.equal(gate.observe(true,62000,true),false,'Sitting here never repeats');
  gate.observe(false,63000,true);gate.observe(false,70000,true);
  assert.equal(gate.observe(true,71000,true),false,'Brief missed detection never repeats');
  gate.observe(false,72000,true);gate.observe(false,87000,true);
  assert.equal(gate.observe(true,88000,true),false);
  assert.equal(gate.observe(true,89000,false),false,'Never interrupt speech');
  assert.equal(gate.observe(true,90000,true),true,'Greet after confirmed absence once idle');
  gate.observe(false,91000,true);gate.observe(false,106000,true);
  gate.observe(true,107000,true);
  assert.equal(gate.observe(true,108000,true),false,'Cooldown prevents repeated rapid greetings');
  assert.equal(gate.observe(true,150000,true),true);

  const {VisitorGreetings,FaceTracker}=harness();
  const visitors=new VisitorGreetings();
  assert.equal(visitors.observe([vector(0)],true,0,true),false);
  assert.equal(visitors.observe([vector(0)],true,1000,true),true);
  assert.equal(visitors.observe([vector(1)],true,2000,true),false);
  assert.equal(visitors.observe([vector(1)],true,3000,true),false,'Global spacing prevents overlapping hellos');
  assert.equal(visitors.observe([vector(1)],true,9000,true),true,'A different person bypasses the first visitor cooldown');
  assert.equal(visitors.observe([vector(0)],true,10000,true),false,'Returning known face is not new');
  assert.equal(visitors.observe([vector(0)],true,18000,true),false);
  const joined=new VisitorGreetings();
  joined.observe([vector(0)],true,0,true);joined.observe([vector(0)],true,1000,true);
  joined.observe([vector(0),vector(1)],true,9000,true);
  assert.equal(joined.observe([vector(0),vector(1)],true,10000,true),true,'Greet someone joining the existing person');
  assert.equal(joined.observe([vector(0),vector(1)],true,70000,true),false,'No repeat for people who remain seated');
  const unknown=new VisitorGreetings();unknown.observe([vector(0)],true,0,true);unknown.observe([vector(0)],true,1000,true);
  unknown.observe([],true,2000,true);unknown.observe([],true,70000,true);
  assert.equal(unknown.observe([vector(0)],true,71000,true),false,'Poor quality face is not absence');
  const tracker=new FaceTracker();
  const first=tracker.update([vector(0)],0).ids[0];
  assert.equal(tracker.update([vector(0)],1000).ids[0],first);
  const borderline=vector(1);borderline[0]=0.34;borderline[1]=Math.sqrt(1-0.34**2);
  assert.equal(tracker.update([borderline],2000).uncertain,true);
  assert.equal(tracker.people.size,1,'Ambiguous comparison must not create a visitor');
  for(let i=1;i<25;i++)tracker.update([vector(i)],i*1000);
  assert.ok(tracker.people.size<=16,'Bound temporary comparison memory');
  tracker.reset();assert.equal(tracker.people.size,0,'Discard all descriptors on camera stop');

  const app=harness();assert.equal(app.stats.uploads,0,'Camera starts off');
  await app.camera.start();await tick();assert.equal(app.button['aria-pressed'],'true');
  assert.equal(app.stats.greetings,0);await app.poll(1000);assert.equal(app.stats.greetings,1);
  await app.poll(70000);assert.equal(app.stats.greetings,1);
  app.camera.stop();assert.equal(app.stats.stops,1);assert.equal(app.video.srcObject,null);
  assert.equal(app.canvas.width,0,'Remove retained snapshot when stopped');assert.equal(app.timers.size,0);

  const hidden=harness();await hidden.camera.start();await tick();hidden.document.hidden=true;hidden.document.listeners.visibilitychange();
  assert.equal(hidden.stats.stops,1);assert.equal(hidden.camera.running,false);
  const ended=harness();await ended.camera.start();await tick();ended.track.listeners.ended();assert.equal(ended.camera.running,false);
  const busy=harness({busy:true});await busy.camera.start();await tick();assert.equal(busy.stats.uploads,0);assert.equal(busy.stats.greetings,0);
  let resolve;
  const cancelled=harness({camera:stream=>new Promise(r=>{resolve=()=>r(stream);})});
  const pending=cancelled.camera.start();cancelled.camera.stop();resolve();await pending;
  assert.equal(cancelled.stats.stops,1);assert.equal(cancelled.stats.uploads,0);
  const denied=harness({camera:async()=>{throw Object.assign(new Error(),{name:'NotAllowedError'});}});
  await denied.camera.start();assert.match(denied.label.textContent,/Camera denied/);assert.equal(denied.camera.running,false);
  const error=harness({failure:true});await error.camera.start();await tick();await error.poll(1000);
  assert.equal(error.stats.greetings,0);assert.match(error.label.textContent,/retrying/);
  console.log('PASS stable visitors, replacements, joining faces, per-visitor cooldown, temporary memory, busy state, camera lifecycle, permissions and failures');
})().catch(error=>{console.error(error);process.exitCode=1;});
