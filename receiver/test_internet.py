"""Loopback HTTPS certificate memory, one receiver, and read-only relay."""
import http.client
import json
from pathlib import Path
import ssl
import sys
import tempfile
import threading
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"broadcaster"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"broadcaster"/"receiver"))
from internet_security import InternetIdentity
from server import State, Server
from internet_receiver import DirectSession, Relay, parse_endpoint

class TestInternet(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.dir=Path(self.temp.name)
        self.state=State()
        self.server=Server(("127.0.0.1",0),self.state,False)
        self.endpoint="127.0.0.1:"+str(self.server.server_port)
        self.identity=InternetIdentity(self.endpoint,self.dir/"broadcaster")
        self.server.internet=self.identity
        self.state.mode="independent"
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.session=DirectSession(self.endpoint,self.dir/"receiver")
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.temp.cleanup()
    def test_address(self):
        self.assertEqual(parse_endpoint("8.8.8.8")[2],"8.8.8.8:8834")
        self.assertEqual(parse_endpoint("https://8.8.8.8:64444/")[2],"8.8.8.8:64444")
        for address in ("http://8.8.8.8","https://example.com","https://8.8.8.8:0","8.8.8.8/other"):
            with self.assertRaises(ValueError):parse_endpoint(address)
    def test_tls_and_single_receiver(self):
        self.session.verify()
        self.assertTrue(self.session.trust_file.exists())
        other=DirectSession(self.endpoint,self.dir/"other")
        with self.assertRaisesRegex(ValueError,"already connected"):other.verify()
        conn=self.session.connection()
        try:
            status,_,data=self.session.request(conn,"/api/live?delay=20")
            self.assertEqual(status,200)
            self.assertEqual(json.loads(data)["mode"],"independent")
            self.assertIsNone(json.loads(data)["sync"])
            conn.request("GET","/api/presentation",headers={"Host":self.endpoint})
            r=conn.getresponse();self.assertEqual(r.status,403);r.read()
        finally:conn.close()
        with self.identity.lock:self.identity.last-=21
        other.verify()
    def test_identity_persistent_and_replacement_rejected(self):
        self.session.verify()
        cert=self.session.trust_file.read_bytes()
        self.server.internet=InternetIdentity(self.endpoint,self.dir/"broadcaster")
        new_session=DirectSession("https://"+self.endpoint,self.dir/"receiver")
        new_session.verify()
        self.assertEqual(new_session.trust_file.read_bytes(),cert)
        self.server.internet=InternetIdentity(self.endpoint,self.dir/"unrelated")
        with self.assertRaises(ssl.SSLError):
            DirectSession(self.endpoint,self.dir/"receiver").verify()
        self.assertEqual(new_session.trust_file.read_bytes(),cert)
    def test_relay(self):
        self.session.verify()
        relay=Relay(self.session)
        threading.Thread(target=relay.serve_forever,daemon=True).start()
        conn=http.client.HTTPConnection("127.0.0.1",relay.server_port,timeout=5)
        try:
            conn.request("GET","/api/live?delay=5")
            r=conn.getresponse();self.assertEqual(r.status,200);self.assertEqual(json.loads(r.read())["mode"],"independent")
            conn.request("GET","/api/live?delay=20")
            r=conn.getresponse();self.assertEqual(r.status,200);r.read()
            conn.request("GET","/api/presentation",headers={"Origin":"http://example.invalid"})
            r=conn.getresponse();self.assertEqual(r.status,403);r.read()
            conn.request("POST","/api/presentation")
            r=conn.getresponse();self.assertEqual(r.status,405);r.read()
        finally:conn.close();relay.shutdown();relay.server_close()

if __name__=="__main__":unittest.main()
