"use strict";
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const directory=__dirname;
const prod=fs.readFileSync(directory+"/../The_Screen_Transporter/broadcaster/receiver/viewer.html","utf8").split("<script>")[1].split("</script>")[0].replace(/restart\(\);\s*$/,"");
const diag=fs.readFileSync(directory+"/diagnostic_viewer.html","utf8").split("<script>")[1].split("</script>")[0].replace(/diagInit\(\);restart\(\);\s*$/,"");
function harness(script){
 let t=100000,rows=[];
 const nodes={},canvasCtx=new Proxy({},{get:(_,key)=>()=>{},set:()=>true});
 function node(id){return nodes[id]??(nodes[id]={value:"10",style:{},classList:{toggle(){}},textContent:"",hidden:false,setAttribute(){},addEventListener(){},clientWidth:800,clientHeight:380,getContext(){return canvasCtx;}})}
 const v=Object.assign(node("v"),{currentTime:100,paused:false,seeking:false,readyState:4,playbackRate:1,buffered:{length:1,start:()=>0,end:()=>110},
 getVideoPlaybackQuality:()=>({totalVideoFrames:200,droppedVideoFrames:3}),
 pause(){this.paused=true;},play(){this.paused=false;return Promise.resolve()},removeAttribute(){},load(){}});
 const c=vm.createContext({console:{log:x=>{if(x.startsWith("ST_DIAG_ROW "))rows.push(x.slice(12).split(","))}},performance:{now:()=>t},crypto:{getRandomValues:a=>a.fill(2)},document:{visibilityState:"visible",getElementById:node,addEventListener(){}},window:{addEventListener(){},devicePixelRatio:1},setTimeout(){},clearTimeout(){},setInterval(){},clearInterval(){},URL:{revokeObjectURL(){}},DOMException,Math,Date,Array,Uint8Array,AbortController,Promise});
 vm.runInContext(script,c);
 function run(x){return vm.runInContext(x,c);}
 function fixture(error,opts={}){
  t=100000;v.currentTime=100-error;v.paused=!!opts.paused;v.seeking=!!opts.seeking;v.playbackRate=1;v.readyState=4;node("recovery").textContent="";
  run("clockOffset=0;current={started:true,mode:'synchronized',sync:{position:100,serverTime:"+ (opts.stale?96:100) +",running:true,limit:200,startAt:0,revision:1},revision:1,bytes:25,wantPlay:false,finalized:false};");
  if(opts.stale)run("current.sync.position=96;");
 }
 return {run,fixture,v,rows,node,settime(x){t=x}};
}
let p=harness(prod),d=harness(diag);
for(const [e,opt] of [[.01,{}],[.05,{}],[-.1,{}],[.4,{}],[-.4,{}],[.8,{}],[-.9,{}],[.2,{paused:true}],[.02,{stale:true}],[.8,{seeking:true}]]){
 p.fixture(e,opt);d.fixture(e,opt);
 p.run("syncPlayback(current)");d.run("syncPlayback(current)");
 assert.strictEqual(d.v.playbackRate,p.v.playbackRate,"phase-loop rate differs");
 assert.strictEqual(d.v.currentTime,p.v.currentTime,"phase-loop seek differs");
 assert.strictEqual(d.v.paused,p.v.paused,"phase-loop pause differs");
}
d=harness(diag);d.fixture(.020);d.run("diagWatch(current)");d.settime(106000);d.run("current.sync.serverTime=106;diagSnapshot('sample')");
let row=d.rows.at(-1);assert.strictEqual(row.length,33);
assert.strictEqual(row[2],"sample");assert.strictEqual(row[3],"1");assert.strictEqual(row[4],"1");
assert(Math.abs(Number(row[10])-20)<.001);
d.run("diagSetRate(1.01)");d.settime(107000);d.run("current.sync.serverTime=107;diagSnapshot('sample')");
let next=d.rows.at(-1);assert(Math.abs(Number(next[12])-Number(row[12])-1.01)<.0001);
d.run("diagSeekTo(100,'hard');diagSnapshot('sample')");assert.strictEqual(d.rows.at(-1)[4],"0");
d.settime(113000);d.run("current.sync.serverTime=113;diagSnapshot('sample')");assert.strictEqual(d.rows.at(-1)[3],"2");
d.run("diagClockSample(112.9,113,113.02,.07,.1,true)");row=d.rows.at(-1);assert.strictEqual(row[2],"clock");assert.strictEqual(row[22],"100.000");assert.strictEqual(row[23],"1");
for(const r of d.rows)assert.strictEqual(r.length,33);
console.log("PASS: 10 production/diagnostic phase-control parity cases, CSV schema, signed phase, rate integral, interruption segmentation, raw RTT and acceptance.");
