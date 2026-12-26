"""Windows gate: actual pinned CEF, direct GETs to unmodified audience server, CSV proof."""
from pathlib import Path
import base64,csv,importlib,shutil,subprocess,sys,tempfile,threading,time
runtime,receiver_src,order_src=[Path(x).resolve() for x in sys.argv[1:]]
with tempfile.TemporaryDirectory(prefix="st-clock-smoke-") as d:
 root=Path(d);viewer=root/"viewer";shutil.copytree(receiver_src,viewer)
 if not (viewer/"filing-lady.webp").exists():
  (viewer/"filing-lady.webp").write_bytes(base64.b64decode((viewer/"filing-lady.webp.b64").read_text()))
 sys.path[:0]=[str(viewer),str(order_src)]
 from server import State,Server
 from webm_mse import WebMOrder
 state=State();srv=Server(("127.0.0.1",0),state,False)
 threading.Thread(target=srv.serve_forever,daemon=True).start()
 logdir=runtime.parent.parent/"logs";before=set(logdir.glob("*.csv"))
 p=subprocess.Popen([str(runtime/"bst_receiver.exe"),f"--self-test=http://127.0.0.1:{srv.server_port}/"],cwd=runtime,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace")
 messages=[]
 def drain():
  for line in p.stdout:
   print(line.strip(),flush=True);messages.append(line.strip())
 threading.Thread(target=drain,daemon=True).start()
 def until(test,timeout,what):
  end=time.monotonic()+timeout
  while time.monotonic()<end:
   if test():return
   if p.poll() is not None:raise RuntimeError(f"Receiver exited during {what}: {p.returncode}")
   time.sleep(.1)
  raise TimeoutError(what)
 try:
  until(lambda:"ST_DIAG_READY" in messages,45,"diagnostic waiting page")
  data=subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=15","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","85","-c:v","libvpx","-deadline","realtime","-cpu-used","8","-g","30","-lag-in-frames","0","-c:a","libopus","-f","webm","-live","1","-cluster_time_limit","1000","pipe:1"],capture_output=True,check=True,timeout=80).stdout
  order=WebMOrder();chunks=order.feed(data);order.finish()
  assert order.clusters>=30
  sid="clock-smoke-0001"
  state.start({"sid":sid,"mime":"video/webm;codecs=vp8,opus","quality":"Clock diagnostic smoke"})
  with state.lock:
   session=state.get(sid)
   for i,chunk in enumerate(chunks[:30]):session.append(i,chunk,time.monotonic())
   assert session.index.init and session.index.latest_media>15
  feed_stop=threading.Event()
  def feed():
   for i in range(30,len(chunks)):
    if feed_stop.wait(.45):return
    with state.lock:session.append(i,chunks[i],time.monotonic())
  threading.Thread(target=feed,daemon=True).start()
  until(lambda:"ST_DIAG_PLAYING" in messages,75,"stable native media progression and CSV")
  assert p.wait(timeout=20)==0
  assert any(m.startswith("ST_DIAG_MUTE element=1 host=") for m in messages), messages
  logs=set(logdir.glob("*.csv"))-before;assert len(logs)==1,logs
  log=logs.pop()
  with log.open(newline="",encoding="utf-8") as f: rows=list(csv.DictReader(f))
  assert all(None not in r and all(v is not None for v in r.values()) for r in rows)
  samples=[r for r in rows if r["event"]=="sample" and r["eligible"]=="1"]
  clocks=[r for r in rows if r["event"]=="clock"]
  assert len(samples)>=3 and len(clocks)>=3, (len(samples),len(clocks))
  assert max(float(r["media_time_s"]) for r in samples)-min(float(r["media_time_s"]) for r in samples)>1.5
  assert max(int(r["decoded_frames"]) for r in samples)>0
  assert all(abs(float(r["phase_error_ms"])-(float(r["target_s"])-float(r["media_time_s"]))*1000)<.003 for r in samples)
  assert all(.95<=float(r["playback_rate"])<=1.05 for r in samples)
  assert any(r["clock_sample_accepted"]=="1" for r in clocks)
  assert int(samples[-1]["bytes_received"])>0
  print(f"PASS: actual CEF playback, media-element mute, group clock and direct WebM GETs; {len(samples)} eligible observations and {len(clocks)} clock samples, CSV validated.",flush=True)
 except Exception:
  for log in sorted(set(logdir.glob("*.csv"))-before):
   print("Latest CSV:",log.name,flush=True)
   print("\n".join(log.read_text(encoding="utf-8").splitlines()[-15:]),flush=True)
  raise
 finally:
  if "feed_stop" in locals():feed_stop.set()
  if p.poll() is None:p.kill();p.wait(timeout=10)
  srv.shutdown();srv.server_close()
