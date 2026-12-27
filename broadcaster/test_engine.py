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
    def test_bounded_contiguous_refill(self):
        from server import MAX_READ, RequestError, Session
        s=Session("test-refill-0001","video/webm","test",4*MAX_READ,120,0)
        # This fixture tests byte transport independently of the WebM parser.
        # Deliberately mix many small and larger fragments; all are contiguous.
        payloads=[bytes([i%251])*n for i,n in enumerate([13,257,40000,150000,350000,400000,700000,3,900,12])]
        stream=b"".join(payloads);offset=0
        for data in payloads:
            s.chunks.append((offset,data,0));offset+=len(data)
        s.end=offset;s.resident=offset
        cursor=0;received=[];requests=0
        while cursor<s.end:
            data,nxt=s.read(cursor)
            self.assertEqual(data,stream[cursor:min(s.end,cursor+MAX_READ)])
            self.assertEqual(nxt,cursor+len(data))
            self.assertGreater(len(data),0)
            self.assertLessEqual(len(data),MAX_READ)
            received.append(data);cursor=nxt;requests+=1
        self.assertEqual(b"".join(received),stream)
        self.assertEqual(requests,(len(stream)+MAX_READ-1)//MAX_READ)
        self.assertLess(requests,len(payloads))
        self.assertEqual(s.read(s.end),(b"",s.end))
        with self.assertRaises(RequestError) as exc:s.read(s.end+1)
        self.assertEqual(exc.exception.status,416)
        # Middle-of-chunk requests, expired prefixes, and unexpected gaps.
        self.assertEqual(s.read(19)[0],stream[19:19+MAX_READ])
        s.chunks.popleft()
        with self.assertRaises(RequestError) as exc:s.read(0)
        self.assertEqual(exc.exception.status,410)
        self.assertEqual(s.read(s.base)[0],stream[s.base:s.base+MAX_READ])
        # A gap after the first retained chunk is also rejected, never
        # silently skipped or returned as a successful partial batch.
        start,data,stamp=s.chunks[1]
        s.chunks[1]=(start+1,data[1:],stamp)
        with self.assertRaises(RequestError) as exc:s.read(s.base)
        self.assertEqual(exc.exception.status,410)

    def test_http_refill_with_round_trip_cost(self):
        from server import MAX_READ
        a=Appliance("127.0.0.1",0)
        try:
            sid="refill-http-0001"
            a.state.start({"sid":sid,"mime":"video/webm","quality":"test"})
            payloads=[bytes([i])*32768 for i in range(64)]
            expected=b"".join(payloads)
            with a.state.lock:
                sess=a.state.get(sid)
                for i,p in enumerate(payloads):sess.chunks.append((i*len(p),p,a.state.clock()))
                sess.end=len(expected);sess.resident=len(expected)
            conn=http.client.HTTPConnection("127.0.0.1",a.server.server_port,timeout=5)
            try:
                data=[];cursor=0;requests=0
                while cursor<len(expected):
                    # A fixed synthetic round trip, not an external network.
                    time.sleep(.02)
                    conn.request("GET",f"/api/read?sid={sid}&offset={cursor}")
                    r=conn.getresponse()
                    self.assertEqual(r.status,200)
                    piece=r.read();nxt=int(r.getheader("X-Next-Offset"))
                    self.assertEqual(nxt,cursor+len(piece));self.assertLessEqual(len(piece),MAX_READ)
                    data.append(piece);cursor=nxt;requests+=1
                self.assertEqual(b"".join(data),expected)
                self.assertEqual(requests,3)
                # Same endpoint, same offset contracts, no new network ports.
                conn.request("GET",f"/api/read?sid={sid}&offset={cursor}")
                r=conn.getresponse();self.assertEqual(r.status,204)
                self.assertEqual(int(r.getheader("X-Next-Offset")),cursor);self.assertEqual(r.read(),b"")
                conn.request("GET",f"/api/read?sid={sid}&offset={cursor+1}")
                r=conn.getresponse();self.assertEqual(r.status,416);r.read()
            finally:conn.close()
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

