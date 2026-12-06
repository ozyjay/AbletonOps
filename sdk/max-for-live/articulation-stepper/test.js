// Run with node test.js. Executes the actual Max script in a simulated Max host.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
let checks=0;
function host() {
  let output=[], jobs=[], now=1000;
  const c={outlet:(...x)=>output.push(x),Date:class {getTime(){return now;}},
    Task:function(fn){this.schedule=ms=>jobs.push({task:this,fn,ms});this.cancel=()=>{jobs=jobs.filter(j=>j.task!==this);};}};
  vm.createContext(c); vm.runInContext(fs.readFileSync(__dirname+'/articulation_stepper.js','utf8'),c);
  return {c, midi:()=>output.filter(x=>x[0]===0).map(x=>x[1]), clear:()=>{output=[];},
    feed:a=>a.forEach(v=>c.msg_int(v)), tick:ms=>{now+=ms;},
    release:()=>{const old=jobs;jobs=[];old.forEach(j=>j.fn());}, jobs:()=>jobs};
}
function check(name,fn){fn();checks++;console.log('PASS '+name);}
check('all 128 values in all four relative formats',()=>{
  const {c}=host();
  for(let m=0;m<4;m++) for(let v=0;v<128;v++) {
    let expected=m===0?(v===64?0:v>64?1:-1):
      (v===0||v===64?0:(m===2?(v>64?1:-1):(v<64?1:-1)));
    assert.equal(c.direction(v,m),expected);
  }
});
check('positive, accelerated, endpoint, reverse, lower endpoint',()=>{
  const h=host(); h.c.ready(); h.c.config('outputmode',1);h.clear();
  h.feed([176,20,65,176,20,100,176,20,65,176,20,63,176,20,1,176,20,63]);
  assert.deepEqual(h.midi(),[176,32,25,176,32,26,176,32,25,176,32,24]);assert.equal(h.c.state,0);
});
check('neutral consumed; CC filtering; channel filter and inversion',()=>{
  const h=host();h.c.ready();h.c.config('outputmode',1);h.c.config('inputchannel',2);h.c.config('invert',1);h.c.select(1);h.clear();
  h.feed([177,20,64,176,20,65,177,21,65,177,20,65]);
  assert.deepEqual(h.midi(),[176,20,65,177,21,65,176,32,24]);
});
check('running status survives consumed CC, unrelated messages remain',()=>{
  const h=host();h.c.ready();h.c.config('outputmode',1);h.clear();
  h.feed([176,20,65,7,99,20,65,144,60,100,61,101,128,60,50,224,1,64,192,12,208,33]);
  assert.deepEqual(h.midi(),[176,32,25,176,7,99,176,32,26,144,60,100,144,61,101,128,60,50,224,1,64,192,12,208,33]);
});
check('real-time, SysEx, system common and malformed fragments',()=>{
  const h=host();h.feed([1,2,240,1,248,2,247,242,1,2,241,3,246]);
  assert.deepEqual(h.midi(),[248,240,1,2,247,242,1,2,241,3,246]);
});
check('SysEx size boundary, overflow recovery and interrupted frames',()=>{
  const h=host();
  const atLimit=[240,...new Array(1022).fill(1),247];
  h.feed(atLimit);assert.deepEqual(h.midi(),atLimit);h.clear();
  h.feed([240,...new Array(65536).fill(1),248,247,144,60,100]);
  assert.deepEqual(h.midi(),[248,144,60,100]);h.clear();
  h.feed([240,1,144,61,100,240,...new Array(1023).fill(1),192,9,240,2,247]);
  assert.deepEqual(h.midi(),[144,61,100,192,9,240,2,247]);
});
check('keyswitch release scheduling, rapid switches, repeat and flush',()=>{
  const h=host();h.c.ready();h.c.next();assert.deepEqual(h.midi(),[144,25,100]);assert.equal(h.jobs()[0].ms,30);
  h.c.next();assert.deepEqual(h.midi(),[144,25,100,128,25,0,144,26,100]);
  h.release();assert.deepEqual(h.midi().slice(-3),[128,26,0]);assert.equal(h.jobs().length,0);
  h.c.send();h.c.flush();assert.equal(h.jobs().length,0);assert.deepEqual(h.midi().slice(-3),[128,26,0]);
});
check('old note/channel released before mapping changes; CC emits no notes',()=>{
  const h=host();h.c.ready();h.c.send();h.c.config('outputchannel',16);h.c.config('outputmode',1);h.c.config('legato',127);h.c.config('outputcc',119);h.c.send();
  assert.deepEqual(h.midi(),[144,24,100,128,24,0,191,119,127]);
});
check('load restore is silent; manual resync sends current articulation',()=>{
  const h=host();h.c.select(2);h.c.send();assert.deepEqual(h.midi(),[]);h.c.ready();assert.deepEqual(h.midi(),[]);
  h.c.send();assert.deepEqual(h.midi(),[144,26,100]);
});
check('optional throttling and reversal after interval',()=>{
  const h=host();h.c.ready();h.c.config('throttle',100);h.c.next();h.c.next();assert.equal(h.c.state,1);
  h.tick(100);h.c.next();assert.equal(h.c.state,2);h.tick(100);h.c.previous();assert.equal(h.c.state,1);
});
check('invalid input and config bounds; instances remain independent',()=>{
  const a=host(),b=host();a.c.ready();a.c.config('velocity',0);a.c.config('duration',0);a.c.config('outputchannel',99);
  assert.equal(a.c.cfg.velocity,1);assert.equal(a.c.cfg.duration,1);assert.equal(a.c.cfg.outputchannel,16);
  a.feed([-1,256,1.5]);assert.deepEqual(a.midi(),[]);a.c.next();assert.equal(b.c.state,0);
});
check('built container, patch connections, parameters and dependencies',()=>{
  const p=JSON.parse(fs.readFileSync(__dirname+'/Articulation Stepper.maxpat')).patcher;
  const a=fs.readFileSync(__dirname+'/Articulation Stepper.amxd');
  assert.equal(a.subarray(0,4).toString(),'ampf');assert.equal(a.subarray(8,12).toString(),'mmmm');
  assert.equal(a.readUInt32LE(28),a.length-32);assert.equal(a.at(-1),0);
  assert.deepEqual(JSON.parse(a.subarray(32,-1).toString()).patcher,p);
  const ids=new Set(p.boxes.map(b=>b.box.id));assert.equal(ids.size,p.boxes.length);
  for(const {patchline:l} of p.lines) {assert.ok(ids.has(l.source[0]));assert.ok(ids.has(l.destination[0]));}
  for(const {box:b} of p.boxes.filter(b=>b.box.parameter_enable)) assert.ok(p.parameters[b.id]);
  assert.ok(fs.existsSync(__dirname+'/'+p.dependency_cache[0].name));
});
check('native Max box ports, IDs and complete device project metadata',()=>{
  const p=JSON.parse(fs.readFileSync(__dirname+'/Articulation Stepper.maxpat')).patcher;
  const boxes=new Map(p.boxes.map(({box:b})=>[b.id,b]));
  for(const b of boxes.values()) {
    assert.match(b.id,/^obj-[1-9][0-9]*$/);
    assert.ok(Number.isInteger(b.numinlets));assert.ok(Number.isInteger(b.numoutlets));
    if(b.maxclass==='live.menu') {
      assert.equal(b.numoutlets,3);
      assert.equal(b.saved_attribute_attributes.valueof.parameter_enum.length,
        b.saved_attribute_attributes.valueof.parameter_mmax+1);
    }
    if(b.maxclass==='textbutton') {assert.equal(b.numoutlets,3);assert.equal(b.mode,0);assert.equal(b.outputmode,1);}
  }
  for(const {patchline:l} of p.lines) {
    assert.ok(l.source[1]<boxes.get(l.source[0]).numoutlets);
    assert.ok(l.destination[1]<boxes.get(l.destination[0]).numinlets);
  }
  assert.deepEqual(p.project.contents,{patchers:{}});
  for(const key of ['layout','searchpath']) assert.equal(typeof p.project[key],'object');
  assert.equal(p.project.amxdtype,0x6d6d6d6d);
});
console.log(`${checks} test groups passed (including 512 decoder cases).`);
