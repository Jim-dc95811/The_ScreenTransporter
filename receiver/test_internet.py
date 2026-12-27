"""Loopback only: HTTPS identity, single receiver, immutable media bytes."""
import http.client
import json
from pathlib import Path
import ssl
import sys
import threading
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"broadcaster"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"broadcaster"/"receiver"))
from internet_security import InternetIdentity
from server import State, Server
from internet_receiver import Pairing, Relay

class TestInternet(unittest.TestCase):
    def setUp(self):
        self.state=State()
        self.server=Server(("127.0.0.1",0),self.state,False)
        self.identity=InternetIdentity("127.0.0.1:"+str(self.server.server_port))
        self.server.internet=self.identity
        self.state.mode="independent"
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.pair=Pairing(self.identity.code)
    def tearDown(self):
        self.server.shutdown();self.server.server_close()
    def test_tls_and_single_receiver(self):
        self.pair.verify()
        other=Pairing(self.identity.code)
        with self.assertRaisesRegex(ValueError,"already connected"):other.verify()
        conn=self.pair.connection()
        try:
            status,_,data=self.pair.request(conn,"/api/live?delay=20")
            self.assertEqual(status,200)
            self.assertEqual(json.loads(data)["mode"],"independent")
            self.assertIsNone(json.loads(data)["sync"])
            conn.request("GET","/api/presentation",headers={"Host":self.pair.endpoint})
            r=conn.getresponse();self.assertEqual(r.status,403);r.read()
        finally:conn.close()
        with self.identity.lock:self.identity.last-=21
        other.verify()
    def test_identity(self):
        wrong=Pairing(self.identity.code);wrong.pin="0"*64
        with self.assertRaises(ssl.SSLError):wrong.verify()
        wrong=Pairing(self.identity.code);wrong.context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with self.assertRaises(ssl.SSLError):wrong.verify()
        wrong=Pairing(self.identity.code);wrong.token="x"*43
        with self.assertRaisesRegex(ValueError,"Pairing rejected"):wrong.verify()
    def test_relay(self):
        self.pair.verify()
        relay=Relay(self.pair)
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
