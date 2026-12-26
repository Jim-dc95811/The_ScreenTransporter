"""Build diagnostic HTML from exact production viewer. Fail closed on a source change."""
from pathlib import Path
import sys, hashlib
d=Path(__file__).resolve().parent
src=Path(sys.argv[1])
base=src.read_text(encoding="utf-8")
assert hashlib.sha256(base.encode('utf-8')).hexdigest()=="33214ffefe3597673aee8ab1cb5a7f9400b5449c46fd788fc6164551225ff64b", "Unexpected viewer bytes"
def rep(old,new,count=1):
 global base
 assert base.count(old)==count,(old[:100],base.count(old),count)
 base=base.replace(old,new)
rep('<video id="v"', '<video id="v" muted')
rep('<title>The Screen Transporter — Viewer</title>','<title>Screen Transporter Clock Diagnostic</title>')
rep('</style></head><body><main>','''
body{display:block;background:#101923}main{position:absolute;inset:0;width:100%;height:100%;margin:0;pointer-events:none}
.video{width:100%;height:100%;aspect-ratio:auto}
#v{filter:brightness(0)}
#diag{position:fixed;inset:0;overflow:auto;background:rgba(17,27,39,.97);z-index:100;pointer-events:auto;padding:18px;color:#eef4f8;font-family:Segoe UI,system-ui,sans-serif}
#diag h1{font-size:24px;letter-spacing:-.4px}#diag .diaghead{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px}
#diag .muted{font-size:12px;color:#aebdcb}#diag .cards{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0}
#diag .card{padding:12px;background:#1a2a3a;border:1px solid #35495c;border-radius:8px}#diag strong{display:block;font-size:23px;font-variant-numeric:tabular-nums;margin-top:4px}
#diagChart{display:block;width:100%;height:52vh;min-height:294px;border:1px solid #35495c;border-radius:8px;background:#14212f}
#diag button{font-size:13px}#diag .note{font-size:12px;margin:6px 0}
@media(max-width:650px){#diag{padding:10px}#diag strong{font-size:16px}#diag .cards{gap:4px}#diag .card{padding:6px}}
</style></head><body><main>''')
rep('</main><script>','''</main>
<article id="diag">
 <div class="diaghead"><div><h1>Screen Transporter · Clock Diagnostic</h1><div class="muted">Read-only measurement · production clock controller · media output concealed and muted</div></div><button id="diagRejoin">Rejoin live</button></div>
 <p id="diagState">Waiting for broadcast</p>
 <div class="cards"><div class="card"><div class="muted">Phase error</div><strong id="diagPhase">—</strong></div><div class="card"><div class="muted">Commanded rate correction</div><strong id="diagRate">0 PPM</strong></div><div class="card"><div class="muted">Buffer ahead</div><strong id="diagBuffer">0.0 s</strong></div></div>
 <canvas id="diagChart" aria-label="Rolling timing diagnostics"></canvas>
 <p class="note" id="diagStats">Waiting for data</p><p class="note" id="diagFrames"></p><p class="note" id="diagStatus"></p>
 <p class="note">Graph: last 15 minutes. Gaps indicate invalid timing samples. Full CSV saved automatically in the package logs folder; no video or audio recordings. Keep this window visible and awake during measurement.</p>
</article><script>''')
rep('if(clockOffset===null||t1-clockSampleAt>30||rtt<=bestRtt+.025){const reset=clockOffset===null||t1-clockSampleAt>30;clockOffset=reset?sample:clockOffset*.8+sample*.2;bestRtt=reset?rtt:Math.min(rtt,bestRtt);clockSampleAt=t1;}',
'''const accepted=clockOffset===null||t1-clockSampleAt>30||rtt<=bestRtt+.025;
    if(accepted){const reset=clockOffset===null||t1-clockSampleAt>30;clockOffset=reset?sample:clockOffset*.8+sample*.2;bestRtt=reset?rtt:Math.min(rtt,bestRtt);clockSampleAt=t1;}
    diagClockSample(t0,t1,data.sync.serverTime,sample,rtt,accepted);''')
rep('current=null;$("recovery").textContent="";video.pause();video.controls=false;video.playbackRate=1;',
    'if(current)diagEvent("destroy");current=null;$("recovery").textContent="";video.pause();video.controls=false;diagSetRate(1);')
rep('video.currentTime=Math.max(r.start, r.end-ctx.delay);','diagSeekTo(Math.max(r.start,r.end-ctx.delay),"independent_start");')
rep('function pauseGroup(ctx){video.playbackRate=1;if(!video.paused)video.pause();}',
    'function pauseGroup(ctx){diagDecision="hold";diagSetRate(1);if(!video.paused)video.pause();}')
rep('video.currentTime=position;ctx.started=true;ctx.wantPlay=true;video.controls=true;',
    'diagSeekTo(position,"initial");ctx.started=true;ctx.wantPlay=true;video.controls=true;')
rep('if(Math.abs(video.currentTime-position)>.12)video.currentTime=position;',
    'if(Math.abs(video.currentTime-position)>.12)diagSeekTo(position,"hold_alignment");')
rep('if(!video.seeking)video.currentTime=position;\n  video.playbackRate=1;\n }else video.playbackRate=Math.abs(drift)<.035?1:Math.max(.95,Math.min(1.05,1+drift*.18));',
    '''diagDecision="hard_seek";if(!video.seeking)diagSeekTo(position,"hard");
  diagSetRate(1);
 }else{diagDecision=Math.abs(drift)<.035?"deadband":"proportional";diagSetRate(Math.abs(drift)<.035?1:Math.max(.95,Math.min(1.05,1+drift*.18)));}''')
rep('current=ctx;\n $("quality")','current=ctx;diagWatch(ctx);\n $("quality")')
rep('video.currentTime=r.start;ctx.started=true;','diagSeekTo(r.start,"end_start");ctx.started=true;')
rep('ctx.finalized=true;video.playbackRate=1;','ctx.finalized=true;diagSetRate(1);')
rep('if(e instanceof Rejoin){destroy();overlay("Rejoining live…");','if(e instanceof Rejoin){diagEvent("rejoin");destroy();overlay("Rejoining live…");')
rep('function restart(){\n generation++;','function restart(){\n diagEvent("restart");generation++;')
rep('restart();\n</script></body></html>',(d/'diagnostic.js').read_text(encoding="utf-8")+'\ndiagInit();restart();\n</script></body></html>')
assert base.count('video.playbackRate=')==1, base.count('video.playbackRate=')
assert base.count('video.currentTime=')==1, base.count('video.currentTime=')
(d/'diagnostic_viewer.html').write_text(base,encoding='utf-8')
payload=base.encode('utf-8')
(d/'diagnostic_viewer.h').write_text('#pragma once\nstatic unsigned char kDiagnosticPage[] = {\n'+
 '\n'.join(','.join(str(v) for v in payload[i:i+28])+',' for i in range(0,len(payload),28))+'\n};\n')
print("Generated diagnostic viewer",len(payload),"bytes")
