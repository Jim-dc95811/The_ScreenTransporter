"""Windows gate: actual appliance viewer, silent test pattern, two native clients.
This is a test dependency only; the distributed receiver has no Python/FFmpeg.
"""
from pathlib import Path
import argparse, base64, importlib, shutil, subprocess, sys, tempfile, threading, time

def run(runtime, receiver_src, order_src, *, wan=False, internet=False):
    with tempfile.TemporaryDirectory(prefix="bst-receiver-smoke-") as d:
        root = Path(d)
        shutil.copytree(receiver_src, root / "viewer")
        viewer = root / "viewer"
        if not (viewer / "filing-lady.webp").exists():
            (viewer / "filing-lady.webp").write_bytes(base64.b64decode((viewer / "filing-lady.webp.b64").read_text()))
        sys.path.insert(0, str(viewer))
        sys.path.insert(0, str(order_src))
        mod = importlib.import_module("server")
        from webm_mse import WebMOrder
        from webm_index import WebMIndex
        mod.ROOT = viewer
        state = mod.State()
        srv = mod.Server(("127.0.0.1", 0), state, False)
        relay=None
        if internet:
            from internet_security import InternetIdentity
            from internet_receiver import DirectSession, Relay
            srv.internet=InternetIdentity(f"127.0.0.1:{srv.server_port}",root/"identity")
            state.mode="independent"
        if wan:
            # Test-only link model: symmetric 180 ms request/response latency
            # plus 5 Mb/s response transfer time. The actual server/client
            # still exchange normal HTTP bytes, exclusively over loopback.
            class SimulatedWAN(mod.Handler):
                def run(self, method):
                    if self.path.startswith("/api/"):time.sleep(.090)
                    return super().run(method)
                def send(self, status, data=b"", ctype="application/octet-stream", extra=None):
                    if self.path.startswith("/api/"):time.sleep(.090+len(data)*8/5_000_000)
                    return super().send(status,data,ctype,extra)
            srv.RequestHandlerClass = SimulatedWAN
        stop_publisher = threading.Event()
        publisher = None
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        if internet:
            session=DirectSession(f"127.0.0.1:{srv.server_port}",root/"trust")
            session.verify()
            relay=Relay(session)
            threading.Thread(target=relay.serve_forever,daemon=True).start()
        clients = []
        messages = []
        def launch():
            p = subprocess.Popen([str(runtime / "bst_receiver.exe"),
                f"--self-test{'-internet' if internet else '-wan' if wan else ''}="+(relay.url if relay else f"http://127.0.0.1:{srv.server_port}/")],
                cwd=runtime, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace")
            i = len(clients)
            clients.append(p)
            messages.append(set())
            def drain():
                for line in p.stdout:
                    line = line.strip()
                    print(f"client {i}: {line}", flush=True)
                    if line.startswith("BST_RECEIVER_"):
                        messages[i].add(line)
            threading.Thread(target=drain, daemon=True).start()
            return i
        def until(predicate, timeout, what):
            end = time.monotonic()+timeout
            while time.monotonic()<end:
                if predicate(): return
                if any(p.poll() not in (None,0) for p in clients):
                    raise RuntimeError(f"Client failed during {what}: {messages}")
                time.sleep(.1)
            raise TimeoutError(f"{what}: {messages}")
        try:
            if not wan:
                first=launch()
                until(lambda:"BST_RECEIVER_LOBBY" in messages[first],45,"native waiting screen")
            # FFmpeg emits a moving test pattern and a silent Opus track.
            # The WAN fixture uses the production resolution, frame rate,
            # video/audio targets, GOP and WebM cluster configuration.
            if wan:
                fixture=["testsrc2=size=1280x720:rate=30","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                    "-t","65","-c:v","libvpx","-pix_fmt","yuv420p","-deadline","realtime","-cpu-used","12",
                    "-threads","4","-b:v","2500k","-g","60","-keyint_min","60","-lag-in-frames","0",
                    "-c:a","libopus","-ar","48000","-b:a","128k","-frame_duration","20"]
            else:
                fixture=["testsrc2=size=320x180:rate=15","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                    "-t","35","-c:v","libvpx","-deadline","realtime","-cpu-used","8","-g","30",
                    "-lag-in-frames","0","-c:a","libopus"]
            data=subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",*fixture,
                "-f","webm","-live","1","-cluster_time_limit","1000","-flush_packets","1","pipe:1"],
                capture_output=True,check=True,timeout=180).stdout
            order=WebMOrder(); chunks=order.feed(data);order.finish()
            assert order.clusters>=15
            sid="receiver-smoke-0001"
            state.start({"sid":sid,"mime":"video/webm;codecs=vp8,opus","quality":"Receiver smoke"})
            schedule=[]
            index=WebMIndex()
            for chunk in chunks:
                index.feed(chunk,0)
                schedule.append((index.latest_media or 0,chunk))
            warm=20 if wan else float("inf")
            with state.lock:
                session=state.get(sid)
                for i,(ts,chunk) in enumerate(schedule):
                    if ts>warm:break
                    session.append(i,chunk,time.monotonic())
                assert session.index.init and session.index.latest_media>(18 if wan else 25)
            if wan:
                publish_epoch=time.monotonic()
                def pace():
                    for i,(ts,chunk) in enumerate(schedule):
                        if ts<=warm:continue
                        if stop_publisher.wait(max(0,publish_epoch+ts-warm-time.monotonic())):return
                        with state.lock:session.append(i,chunk,time.monotonic())
                publisher=threading.Thread(target=pace,daemon=True);publisher.start()
            launch()
            until(lambda:all("BST_RECEIVER_PLAY" in m for m in messages),95 if wan else 65,
                "one native window sustaining playback with WAN simulation" if wan else "two native windows decoding/advancing")
            for p in clients:
                assert p.wait(timeout=20)==0, "Native clean shutdown failed"
            print("WAN_SIMULATION=PASS: sustained native CEF 720p30 playback (180 ms RTT, 5 Mb/s, paced live media)."
                if wan else "LAN_SMOKE=PASS: two native CEF windows, waiting page, late join and clean exit.",flush=True)
        finally:
            stop_publisher.set()
            if publisher:publisher.join(timeout=5)
            for p in clients:
                if p.poll() is None:
                    p.kill();p.wait(timeout=10)
            if relay:relay.shutdown();relay.server_close()
            srv.shutdown();srv.server_close()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("runtime",type=Path)
    p.add_argument("viewer",type=Path)
    p.add_argument("order",type=Path)
    a=p.parse_args()
    run(a.runtime.resolve(),a.viewer.resolve(),a.order.resolve())
    run(a.runtime.resolve(),a.viewer.resolve(),a.order.resolve(),wan=True,internet=True)

