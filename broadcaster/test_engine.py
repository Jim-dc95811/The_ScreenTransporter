import http.client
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
    def test_wan_endpoint(self):
        from server import parse_wan_endpoint
        self.assertEqual(parse_wan_endpoint("http://8.8.8.8:64444/"),"8.8.8.8:64444")
        self.assertEqual(parse_wan_endpoint("8.8.8.8"),"8.8.8.8:8834")
        for bad in ("localhost","192.168.0.1","100.64.0.1","224.1.1.1","8.8.8.8:0","8.8.8.8:65536","8.8.8.8/path"):
            with self.assertRaises(ValueError): parse_wan_endpoint(bad)
        # All actual connections stay on loopback. External addresses are
        # synthetic HTTP Host strings and are never contacted.
        for authority in (None,"8.8.8.8:64444","8.8.8.8:80"):
            a=Appliance("127.0.0.1",0,wan_endpoint=authority)
            try:
                def request(host,path="/api/presentation",method="GET",**headers):
                    conn=http.client.HTTPConnection("127.0.0.1",a.server.server_port,timeout=3)
                    try:
                        conn.request(method,path,headers={"Host":host,**headers})
                        resp=conn.getresponse();resp.read();return resp.status
                    finally:conn.close()
                self.assertEqual(request(f"127.0.0.1:{a.server.server_port}"),200)
                self.assertEqual(request("8.8.4.4:64444"),403)
                if authority is None:
                    self.assertEqual(request("8.8.8.8:64444"),403)
                else:
                    self.assertEqual(request(authority),200)
                    self.assertEqual(request(authority,Origin="http://"+authority),200)
                    self.assertEqual(request(authority,Origin="http://8.8.4.4:64444"),403)
                    self.assertEqual(request(authority,**{"Sec-Fetch-Site":"cross-site"}),403)
                    self.assertEqual(request(authority,"/api/start","POST"),405)
                    self.assertEqual(request(authority,"/camera"),404)
                    if authority.endswith(":80"):
                        self.assertEqual(request("8.8.8.8"),200)
                        self.assertEqual(request(authority,Origin="http://8.8.8.8"),200)
                    else:self.assertEqual(request("8.8.8.8:8834"),403)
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

