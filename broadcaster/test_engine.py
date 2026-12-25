import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from engine import Appliance, Inbox, SAMPLES, RATE, source_request, FRAME_BYTES

class TimelineTests(unittest.TestCase):
    def test_silent_hold_and_audio_epochs(self):
        q=Inbox();pix=bytes(FRAME_BYTES);q.frame(100000,pix,now=0)
        frame,silence=q.tick(0,None)
        self.assertIs(frame,pix);self.assertEqual(silence,bytes(SAMPLES*8))
        q.audio_epoch();sample=b"\x00\x00\x00\x3f"*2
        q.pcm(100000+1000000//30,1033,SAMPLES,sample*SAMPLES)
        _,pcm=q.tick(1,pix);self.assertEqual(pcm,sample*SAMPLES)
        q.audio_epoch()
        _,pcm=q.tick(2,pix);self.assertEqual(pcm,bytes(SAMPLES*8))
        q.pcm(100000+100000,2000,SAMPLES,sample*SAMPLES)
        _,pcm=q.tick(3,pix);self.assertEqual(pcm,sample*SAMPLES)
        self.assertEqual(q.epochs,2)
        self.assertEqual(q.audio_bytes,0)
    def test_only_region(self):
        for kind in ("web", "file", "address", "camera", "desktop", ""):
            with self.assertRaises(ValueError): source_request(kind, "")
        self.assertEqual(source_request("region",(100,100,400,300,1024,768)),("region","100,100,400,300,1024,768"))
    def test_audience_read_only(self):
        from server import State, Server
        with self.assertRaises(ValueError): Server(("127.0.0.1",0), State(), True)
        a=Appliance("127.0.0.1",0)
        try:
            for path in ("api/start","api/presentation","api/chunk","api/finish"):
                request=urllib.request.Request(a.url+path,data=b"{}",method="POST")
                with self.assertRaises(urllib.error.HTTPError) as e: urllib.request.urlopen(request)
                self.assertEqual(e.exception.code,405)
            for path in ("camera","api/info","api/qr","recorder.html"):
                with self.assertRaises(urllib.error.HTTPError) as e: urllib.request.urlopen(a.url+path)
                self.assertEqual(e.exception.code,404)
        finally:a.close()
    def test_read_only_lobby(self):
        a=Appliance("127.0.0.1",0)
        try:
            with urllib.request.urlopen(a.url) as r: self.assertIn(b"filing-lady.webp",r.read())
            with urllib.request.urlopen(a.url+"api/presentation") as r:
                info=json.load(r);self.assertEqual(info["mode"],"synchronized");self.assertEqual(info["delay"],10)
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(a.url+"camera")
            self.assertEqual(e.exception.code,404)
            self.assertEqual(a.resync()["mode"],"synchronized")
        finally:a.close()

if __name__=="__main__":unittest.main(verbosity=2)
