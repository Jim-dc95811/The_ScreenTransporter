// Diagnostic instrumentation. The production phase loop and MSE delivery remain unchanged.
const DIAG_HEADER="utc_iso,local_elapsed_s,event,segment,eligible,session_index,group_revision,server_time_s,target_s,media_time_s,phase_error_ms,playback_rate,command_integral_local_s,buffer_ahead_s,paused,seeking,ready_state,decoded_frames,dropped_frames,bytes_received,raw_clock_offset_s,applied_clock_offset_s,rtt_ms,clock_sample_accepted,clock_midpoint_local_s,metadata_age_s,group_running,target_limited,visible,seek_commands,rate_changes,clock_sample_server_s,decision";
const diagStart=performance.now()/1000;
let diagSession=0,diagSeg=0,diagLastEligible=false,diagNotBefore=diagStart+5;
let diagRate=video.playbackRate,diagRateAt=diagStart,diagIntegral=0,diagSeek=0,diagRateChanges=0;
let diagClock=null,diagDecision="waiting",diagGraph=[],diagSamples=0,diagClockCount=0,diagHardSeeks=0;
let diagFirstMedia=null,diagProof=false;
function diagNumber(n,d=6){return typeof n==="number"&&Number.isFinite(n)?n.toFixed(d):"";}
function diagFlag(v){return v?1:0;}
function diagNow(){return performance.now()/1000;}
function diagIntegrate(now=diagNow()){
 if(now>=diagRateAt)diagIntegral+=(now-diagRateAt)*diagRate;
 diagRateAt=now;return diagIntegral;
}
function diagSetRate(rate){
 const before=video.playbackRate;
 if(before!==rate){
  diagIntegrate();video.playbackRate=rate;diagRate=video.playbackRate;diagRateChanges++;
 }else if(diagRate!==before){diagIntegrate();diagRate=before;}
}
function diagInvalidate(){diagNotBefore=diagNow()+5;diagLastEligible=false;}
function diagSnapshot(event,clock=null,override=null){
 const now=diagNow(),ctx=current,sync=ctx?.sync;
 const target=sync?targetAt(sync):null,pos=video.currentTime;
 const phase=Number.isFinite(target)&&Number.isFinite(pos)?(target-pos)*1000:null;
 const age=sync&&clockOffset!==null?nowServer()-sync.serverTime:null;
 const limited=Number.isFinite(target)&&Number.isFinite(sync?.limit)&&target>=sync.limit-.05;
 const ahead=ctx?.started?rangeAtTime().ahead:0;
 const visible=document.visibilityState==="visible";
 const eligible=!!(ctx?.started&&!ctx.finalized&&ctx.mode==="synchronized"&&sync?.running&&
   Number.isFinite(target)&&Number.isFinite(age)&&age>=-.25&&age<=1.5&&!limited&&
   !video.paused&&!video.seeking&&video.readyState>=3&&ahead>=.5&&visible&&
   now>=diagNotBefore&&!$("recovery").textContent);
 if(event==="sample"){if(eligible&&!diagLastEligible)diagSeg++;diagLastEligible=eligible;}
 let q=null;try{q=video.getVideoPlaybackQuality?.();}catch{}
 const c=clock||diagClock;
 const row=[new Date().toISOString(),diagNumber(now-diagStart,3),event,diagSeg,diagFlag(eligible),
   ctx?.diagSession??"",Number.isFinite(ctx?.revision)?ctx.revision:"",
   diagNumber(sync?.serverTime),diagNumber(target),diagNumber(pos),diagNumber(phase,3),
   diagNumber(video.playbackRate,9),diagNumber(diagIntegrate(now)),diagNumber(ahead,3),
   diagFlag(video.paused),diagFlag(video.seeking),video.readyState,
   q?.totalVideoFrames??"",q?.droppedVideoFrames??"",ctx?.bytes??0,
   diagNumber(c?.raw),diagNumber(clockOffset),diagNumber(c?.rtt*1000,3),
   c?diagFlag(c.accepted):"",diagNumber(c?.mid),diagNumber(age,3),
   diagFlag(sync?.running),diagFlag(limited),diagFlag(visible),diagSeek,diagRateChanges,
   diagNumber(c?.server),override||diagDecision];
 console.log("ST_DIAG_ROW "+row.join(","));
 if(event==="sample"){
  diagSamples++;
  diagGraph.push({t:now-diagStart,phase:eligible?phase:null,rate:eligible?(video.playbackRate-1)*1e6:null,buffer:ctx?ahead:null});
  while(diagGraph.length>900)diagGraph.shift();
  $("diagPhase").textContent=Number.isFinite(phase)?(phase>=0?"+":"")+phase.toFixed(1)+" ms":"—";
  $("diagRate").textContent=((video.playbackRate-1)*1e6).toFixed(0)+" PPM";
  $("diagBuffer").textContent=ahead.toFixed(2)+" s";
  $("diagState").textContent=eligible?"Measuring stable playback":ctx?"Waiting for stable playback":"Waiting for broadcast";
  $("diagStatus").textContent=$("status").textContent;
  $("diagStats").textContent=diagSamples+" samples · "+diagHardSeeks+" hard seeks · "+diagSeg+" valid segments · "+diagClockCount+" clock samples";
  $("diagFrames").textContent=q?q.totalVideoFrames+" decoded · "+q.droppedVideoFrames+" dropped":"Frame counters unavailable";
  drawDiag();
  if(diagSamples%5===0)console.log("ST_DIAG_STATE "+$("diagState").textContent+" | "+$("status").textContent+" | "+$("recovery").textContent+" | "+(ctx?.autoplayBlocked?"autoplay blocked":""));
  if(!eligible)diagFirstMedia=null;
  if(!diagProof&&eligible&&q?.totalVideoFrames>0&&video.muted){
    if(diagFirstMedia===null)diagFirstMedia=pos;
    if(pos-diagFirstMedia>1.5){diagProof=true;console.log("ST_DIAG_PLAYING_MUTED");}
  }
 }
}
function diagClockSample(t0,t1,server,raw,rtt,accepted){
 diagClock={mid:(t0+t1)/2,server,raw,rtt,accepted};diagClockCount++;
 diagSnapshot("clock",diagClock);
}
function diagSeekTo(position,reason){
 diagSeek++;if(reason==="hard")diagHardSeeks++;
 diagSnapshot("seek_command",null,reason);
 diagInvalidate();video.currentTime=position;
}
function diagEvent(event){diagInvalidate();diagSnapshot(event);}
function diagWatch(ctx){ctx.diagSession=++diagSession;diagDecision="join";diagFirstMedia=null;diagEvent("watch_start");}
function drawDiag(){
 const canvas=$("diagChart"),w=Math.max(300,canvas.clientWidth),h=canvas.clientHeight||360,dpr=Math.min(2,window.devicePixelRatio||1);
 if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
  canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
 }
 const g=canvas.getContext("2d");g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,w,h);
 const left=72,right=w-18,top=25,one=Math.floor((h-58)/3),bottom=top+3*one;
 const last=diagGraph.at(-1)?.t??1,first=Math.max(0,last-900),pts=diagGraph;
 const maxPhase=Math.max(50,...pts.map(p=>Math.abs(p.phase??0)))*1.10;
 const maxRate=Math.max(100,...pts.map(p=>Math.abs(p.rate??0)))*1.10;
 const maxBuf=Math.max(10,...pts.map(p=>p.buffer??0))*1.10;
 function px(t){return left+(right-left)*(t-first)/Math.max(1,last-first);}
 function panel(i,title,color,key,lo,hi){
  const y=top+i*one,ph=one-20,yy=v=>y+ph-(v-lo)/(hi-lo)*ph;
  g.font="12px Segoe UI, sans-serif";g.fillStyle="#edf4fa";g.fillText(title,left,y-5);
  g.strokeStyle="#34465a";g.lineWidth=1;g.strokeRect(left,y,right-left,ph);
  for(const val of [lo,(lo+hi)/2,hi]){
   const py=yy(val);g.beginPath();g.moveTo(left,py);g.lineTo(right,py);g.stroke();
   g.fillStyle="#aebcc9";g.textAlign="right";g.fillText(val.toFixed(key==="buffer"?1:0),left-7,py+4);g.textAlign="left";
  }
  if(lo<0&&hi>0){g.strokeStyle="#8193a5";g.setLineDash([4,4]);g.beginPath();g.moveTo(left,yy(0));g.lineTo(right,yy(0));g.stroke();g.setLineDash([]);}
  g.strokeStyle=color;g.lineWidth=1.7;g.beginPath();let connected=false;
  for(const p of pts){const v=p[key];if(v===null||!Number.isFinite(v)||p.t<first){connected=false;continue;}
   const x=px(p.t),py=yy(v);if(connected)g.lineTo(x,py);else g.moveTo(x,py);connected=true;}
  g.stroke();
 }
 panel(0,"Phase error (ms) · positive = behind","#f2bd62","phase",-maxPhase,maxPhase);
 panel(1,"Current commanded rate correction (PPM)","#6dd3dd","rate",-maxRate,maxRate);
 panel(2,"Buffer ahead (seconds)","#91d1a3","buffer",0,maxBuf);
 g.fillStyle="#aebcc9";g.font="11px Segoe UI, sans-serif";
 const f=t=>Math.floor(t/3600)+":"+String(Math.floor(t/60)%60).padStart(2,"0")+":"+String(Math.floor(t)%60).padStart(2,"0");
 g.fillText(f(first),left,bottom+1);g.textAlign="right";g.fillText(f(last),right,bottom+1);g.textAlign="left";
}
function diagInit(){
 // Media-element mute is the primary output guarantee; CEF host mute is requested as defense in depth.
 video.muted=true;video.addEventListener("volumechange",()=>{if(!video.muted)video.muted=true;});
 for(const name of ["playing","waiting","stalled","pause","seeking","seeked","ended","error"])
  video.addEventListener(name,()=>diagEvent(name));
 video.addEventListener("ratechange",()=>diagSnapshot("rate_change"));
 document.addEventListener("visibilitychange",()=>diagEvent("visibility"));
 $("diagRejoin").onclick=()=>{$("join").click();};
 setInterval(()=>diagSnapshot("sample"),1000);
 window.addEventListener("resize",drawDiag);
 console.log("ST_DIAG_READY");diagSnapshot("launch");drawDiag();
}
