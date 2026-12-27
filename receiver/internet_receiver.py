"""Paired HTTPS transport for the dedicated Internet Edition player.

The local viewer sees only a loopback read-only adapter. Every remote
request uses a verified TLS connection; no OS trust changes or exceptions.
"""
import base64
import hashlib
import hmac
import http.client
import http.server
import ipaddress
import json
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import threading
from urllib.parse import urlsplit

PATHS = {"/", "/index.html", "/filing-lady.webp", "/api/live", "/api/init", "/api/read", "/api/presentation"}
HEADERS = {"content-type", "cache-control", "x-content-type-options", "x-frame-options",
           "referrer-policy", "cross-origin-resource-policy", "content-security-policy",
           "permissions-policy", "x-next-offset"}
MAX_BODY = 16*1024*1024


class Pairing:
    def __init__(self, code):
        if not code.startswith("STI1-") or len(code)>8192:
            raise ValueError("Paste the complete Internet Edition pairing code.")
        try:
            p=json.loads(base64.b64decode(code[5:],altchars=b"-_",validate=True))
            if set(p)!={"v","endpoint","ca","pin","token"} or p["v"]!=1: raise ValueError()
            host,port=p["endpoint"].split(":")
            ip=ipaddress.IPv4Address(host)
            if str(ip)!=host or ip.is_multicast or ip.is_unspecified or not re.fullmatch(r"[1-9][0-9]{0,4}",port) or int(port)>65535: raise ValueError()
            if not re.fullmatch(r"[0-9a-f]{64}",p["pin"]) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",p["token"]): raise ValueError()
            pem=ssl.DER_cert_to_PEM_cert(base64.b64decode(p["ca"],validate=True))
            self.context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            self.context.minimum_version=ssl.TLSVersion.TLSv1_2
            self.context.load_verify_locations(cadata=pem)
            self.context.set_alpn_protocols(["http/1.1"])
            self.host,self.port,self.endpoint=host,int(port),p["endpoint"]
            self.pin,self.token=p["pin"],p["token"]
        except (ValueError,TypeError,KeyError,ssl.SSLError,AttributeError) as e:
            raise ValueError("Invalid or incomplete pairing code.") from e
        self.client=secrets.token_hex(16)

    def connection(self):
        return PinnedConnection(self)

    def request(self, conn, path):
        conn.request("GET",path,headers={"Host":self.endpoint,"Authorization":"ScreenTransporter "+self.token,
                   "X-ScreenTransporter-Client":self.client,"Accept-Encoding":"identity"})
        response=conn.getresponse()
        data=response.read(MAX_BODY+1)
        if len(data)>MAX_BODY:
            conn.close()
            raise ValueError("Unexpected oversized response")
        return response.status, response.getheaders(), data

    def verify(self):
        conn=self.connection()
        try:
            status,_,data=self.request(conn,"/api/presentation")
            if status==409: raise ValueError("A receiver is already connected. Close it and wait 20 seconds.")
            if status!=200: raise ValueError("Pairing rejected. Copy a fresh code from the broadcaster.")
            p=json.loads(data)
            if p.get("mode")!="independent" or p.get("sync") is not None:
                raise ValueError("This is not an Internet Edition broadcaster.")
        finally:
            conn.close()


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self,pair):
        super().__init__(pair.host,pair.port,context=pair.context,timeout=12)
        self.pin=pair.pin
    def connect(self):
        super().connect()
        actual=hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
        if not hmac.compare_digest(actual,self.pin):
            self.close()
            raise ssl.SSLError("Paired broadcaster certificate identity does not match")


class RelayHandler(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    disable_nagle_algorithm=True
    def setup(self):
        super().setup()
        self.connection.settimeout(20)
        self.upstream=self.server.pair.connection()
    def finish(self):
        try:
            if hasattr(self,"upstream"):self.upstream.close()
        finally:super().finish()
    def log_message(self,*args):pass
    def fail(self,status,message):
        self.close_connection=True
        body=json.dumps({"error":message}).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Connection","close")
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):self.fail(405,"Read-only viewer")
    def do_GET(self):
        try:
            host=f"127.0.0.1:{self.server.server_port}"
            u=urlsplit(self.path)
            if u.scheme or u.netloc or u.fragment or len(self.path)>4096 or u.path not in PATHS:
                return self.fail(404,"Viewer path not allowed")
            if self.headers.get_all("Host")!=[host] or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Content-Length") not in (None,["0"]):
                return self.fail(403,"Local request denied")
            if self.headers.get_all("Origin") not in (None,["http://"+host]) or self.headers.get_all("Sec-Fetch-Site") not in (None,["same-origin"],["none"]):
                return self.fail(403,"Cross-origin request denied")
            for attempt in range(2):
                try:
                    status,headers,data=self.server.pair.request(self.upstream,self.path)
                    break
                except ssl.SSLError:
                    self.upstream.close()
                    return self.fail(502,"HTTPS identity verification failed. Re-pair using a fresh code.")
                except (OSError,http.client.HTTPException):
                    self.upstream.close()
                    if attempt: return self.fail(503,"HTTPS connection interrupted; retrying")
            self.send_response(status)
            for name,value in headers:
                if name.lower() in HEADERS:self.send_header(name,value)
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            if data:self.wfile.write(data)
        except (OSError,ValueError,http.client.HTTPException):
            self.close_connection=True


class Relay(http.server.ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,pair):
        self.pair=pair
        self.slots=threading.BoundedSemaphore(12)
        super().__init__(("127.0.0.1",0),RelayHandler)
    def process_request(self,request,address):
        if not self.slots.acquire(False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:
            self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()
    @property
    def url(self):return f"http://127.0.0.1:{self.server_port}/"


def main():
    import tkinter as tk
    from tkinter import ttk, messagebox
    root=tk.Tk()
    root.title("ScreenTransporter HTTPS Internet Receiver")
    root.geometry("610x230")
    frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="ScreenTransporter Internet Edition",font=("Segoe UI",18,"bold")).pack(anchor="w")
    ttk.Label(frame,text="Paste the private pairing code from the broadcaster.\nThe code includes the public HTTPS address and certificate.").pack(anchor="w",pady=8)
    code=ttk.Entry(frame,show="•");code.pack(fill="x",pady=5);code.focus_set()
    status=tk.StringVar(value="One receiver • adjustable 5 / 10 / 20 second buffer")
    ttk.Label(frame,textvariable=status,wraplength=560).pack(anchor="w",pady=5)
    result=[]
    def connect():
        try:pair=Pairing(code.get().strip())
        except ValueError as e:messagebox.showerror("Pairing",str(e),parent=root);return
        status.set("Verifying https://"+pair.endpoint+" …")
        btn.configure(state="disabled")
        def worker():
            try:pair.verify();result.append((pair,None))
            except (ValueError,OSError,http.client.HTTPException) as exc:result.append((None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
        def poll():
            if not result:root.after(100,poll);return
            p,error=result.pop()
            if error:
                status.set("Not connected.");btn.configure(state="normal")
                messagebox.showerror("HTTPS connection",error,parent=root);return
            code.delete(0,"end")
            root.withdraw()
            relay=Relay(p)
            threading.Thread(target=relay.serve_forever,daemon=True).start()
            runtime=Path(__file__).resolve().parent/"runtime"
            try:process=subprocess.Popen([str(runtime/"bst_receiver.exe"),"--internet-local="+relay.url],cwd=runtime,creationflags=subprocess.CREATE_NO_WINDOW)
            except OSError as e:
                relay.shutdown();relay.server_close();root.deiconify()
                btn.configure(state="normal");messagebox.showerror("Receiver",str(e),parent=root);return
            def watch():
                if process.poll() is None:root.after(300,watch);return
                relay.shutdown();relay.server_close();root.destroy()
            root.after(300,watch)
        root.after(100,poll)
    btn=ttk.Button(frame,text="Connect securely",command=connect);btn.pack(anchor="e",pady=5)
    root.bind("<Return>",lambda _:connect() if str(btn["state"])!="disabled" else None)
    root.mainloop()

if __name__=="__main__":main()
