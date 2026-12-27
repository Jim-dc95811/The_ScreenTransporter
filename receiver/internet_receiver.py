"""Direct HTTPS transport for the Internet Edition player.

A first connection automatically remembers the host certificate (TOFU).
Subsequent connections verify the saved certificate and exact IP; no
application requests are sent during initial certificate discovery.
The local player uses a read-only loopback adapter. No OS trust changes.
"""
import hashlib
import hmac
import http.client
import http.server
import ipaddress
import json
import os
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


def parse_endpoint(value):
    value=value.strip()
    if value.startswith("https://"):value=value[8:]
    if value.endswith("/"):value=value[:-1]
    host,sep,port=value.partition(":")
    try:
        ip=ipaddress.IPv4Address(host)
        if str(ip)!=host or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
            raise ValueError()
        if not sep:port="8834"
        if not re.fullmatch(r"[1-9][0-9]{0,4}",port) or int(port)>65535:raise ValueError()
        return host,int(port),f"{host}:{port}"
    except ValueError as e:
        raise ValueError("Enter an IPv4 address and optional port, or an HTTPS address.") from e


def receiver_directory():
    return Path(os.environ.get("LOCALAPPDATA",str(Path.home()))) / "ScreenTransporterInternetDirect" / "receiver"


class DirectSession:
    def __init__(self, address, directory=None):
        self.host,self.port,self.endpoint=parse_endpoint(address)
        self.directory=Path(directory) if directory is not None else receiver_directory()
        self.trust_file=self.directory/(self.host+"-"+str(self.port)+".pem")
        self.context=None
        self.client=secrets.token_hex(16)

    def prepare(self):
        # Certificate-only discovery for a new endpoint. This is trust on
        # first use, not independent proof of the peer's initial identity.
        # No HTTP request/media flows in the discovery handshake.
        saved=self.trust_file.exists()
        pem=self.trust_file.read_text(encoding="ascii") if saved else ssl.get_server_certificate((self.host,self.port),timeout=10)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cadata=pem)
        context.set_alpn_protocols(["http/1.1"])
        self.pin=hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
        self.context=context
        return pem,saved

    def connection(self):
        if self.context is None:raise ValueError("Connect to the broadcaster first")
        return PinnedConnection(self)

    def request(self, conn, path):
        conn.request("GET",path,headers={"Host":self.endpoint,
                     "X-ScreenTransporter-Client":self.client,"Accept-Encoding":"identity"})
        response=conn.getresponse()
        data=response.read(MAX_BODY+1)
        if len(data)>MAX_BODY:
            conn.close();raise ValueError("Unexpected oversized response")
        return response.status,response.getheaders(),data

    def verify(self):
        pem,saved=self.prepare()
        conn=self.connection()
        try:
            status,_,data=self.request(conn,"/api/presentation")
            if status==409:raise ValueError("A receiver is already connected. Close it and wait 20 seconds.")
            if status!=200:raise ValueError("This address is not accepting Internet Receiver connections.")
            p=json.loads(data)
            if p.get("mode")!="independent" or p.get("sync") is not None:
                raise ValueError("This is not an Internet Edition broadcaster.")
        finally:
            conn.close()
        # Only retain the certificate after verified TLS and the expected
        # read-only endpoint. Never silently replace a remembered identity.
        if not saved:
            self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
            try:
                with self.trust_file.open("x",encoding="ascii") as f:f.write(pem)
            except FileExistsError:
                if self.trust_file.read_text(encoding="ascii")!=pem:
                    raise ssl.SSLError("Broadcaster identity changed during connection")
        return self


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self,session):
        super().__init__(session.host,session.port,context=session.context,timeout=12)
        self.pin=session.pin
    def connect(self):
        super().connect()
        actual=hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
        if not hmac.compare_digest(actual,self.pin):
            self.close()
            raise ssl.SSLError("Broadcaster certificate identity does not match")


class RelayHandler(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    disable_nagle_algorithm=True
    def setup(self):
        super().setup()
        self.connection.settimeout(20)
        self.upstream=self.server.session.connection()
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
                    status,headers,data=self.server.session.request(self.upstream,self.path)
                    break
                except ssl.SSLError:
                    self.upstream.close()
                    return self.fail(502,"HTTPS identity verification failed. Close and reconnect to the correct broadcaster.")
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
    def __init__(self,session):
        self.session=session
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
    root.geometry("570x208")
    frame=ttk.Frame(root,padding=18);frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="ScreenTransporter Internet Receiver",font=("Segoe UI",18,"bold")).pack(anchor="w")
    ttk.Label(frame,text="Broadcaster IP address and port").pack(anchor="w",pady=(12,2))
    address=ttk.Entry(frame);address.pack(fill="x",pady=(0,5));address.focus_set()
    saved_address=receiver_directory()/"last-address.txt"
    try:address.insert(0,saved_address.read_text(encoding="ascii").strip())
    except OSError:pass
    status=tk.StringVar(value="HTTPS  •  One receiver  •  5 / 10 / 20 second buffer")
    ttk.Label(frame,textvariable=status,wraplength=530).pack(anchor="w",pady=5)
    result=[]
    def connect():
        try:session=DirectSession(address.get())
        except ValueError as e:messagebox.showerror("Address",str(e),parent=root);return
        status.set("Connecting to https://"+session.endpoint+" …")
        btn.configure(state="disabled")
        def worker():
            try:session.verify();result.append((session,None))
            except (ValueError,OSError,http.client.HTTPException) as exc:result.append((None,exc))
        threading.Thread(target=worker,daemon=True).start()
        def poll():
            if not result:root.after(100,poll);return
            session_ok,error=result.pop()
            if error:
                status.set("Not connected.");btn.configure(state="normal")
                if isinstance(error,ssl.SSLCertVerificationError) and session.trust_file.exists():
                    # Exceptional recovery only; never auto-forget a known peer.
                    if messagebox.askyesno("Broadcaster identity changed",
                        "The saved broadcaster certificate no longer matches. If you intentionally replaced the broadcaster, forget the saved identity and connect again. Forget it now?",
                        parent=root):
                        try:session.trust_file.unlink()
                        except OSError as e:messagebox.showerror("Saved identity",str(e),parent=root)
                    return
                messagebox.showerror("HTTPS connection",str(error),parent=root);return
            try:saved_address.write_text(session_ok.endpoint+"\n",encoding="ascii")
            except OSError:pass
            root.withdraw()
            relay=Relay(session_ok)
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
    btn=ttk.Button(frame,text="Connect",command=connect);btn.pack(anchor="e",pady=5)
    root.bind("<Return>",lambda _:connect() if str(btn["state"])!="disabled" else None)
    root.mainloop()

if __name__=="__main__":main()
