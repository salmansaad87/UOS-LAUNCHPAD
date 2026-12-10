"""UOS Launchpad: a local control plane for one reviewed service."""
import argparse, hashlib, hmac, json, os, re, secrets, signal, subprocess, sys
import threading, time, urllib.request, urllib.error, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "plugins" / "bridge86"

def secure_text(path, text, reuse=False):
    if path.exists() and reuse:
        if path.is_symlink():
            raise OSError("Refusing symlink for credential")
        if os.name != "nt":
            path.chmod(0o600)
        return path.read_text().strip()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(text + "\n")
    return text

class Manager:
    def __init__(self, state, port):
        self.state=state.resolve()
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            self.state.chmod(0o700)
        self.port=port
        self.url=f"http://127.0.0.1:{port}"
        self.process=None
        self.lock=threading.RLock()
        self.log=self.state / "bridge86.log"
        self.device=secure_text(self.state/"android-device-code", secrets.token_urlsafe(32), reuse=True)
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", self.device):
            raise ValueError("Invalid local Android device code")

    def status(self):
        with self.lock:
            proc=self.process
            code=proc.poll() if proc else None
            listening=False
            if proc and code is None and "BRIDGE86 listening on " in self.logs():
                try:
                    with urllib.request.urlopen(self.url+"/v1/health", timeout=.7) as r:
                        listening=json.load(r).get("ok") is True
                except (OSError,ValueError):
                    pass
            label=("healthy" if listening else "starting") if proc and code is None else ("failed" if code not in (None,0) else "stopped")
            return {"id":"bridge86","status":label,"url":self.url,"pid":proc.pid if proc and code is None else None,"exit_code":code}

    def start(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                return self.status()
            expected=(PLUGIN/"SOURCE.txt").read_text().split("Bundled SHA-256: ")[-1].strip()
            if not hmac.compare_digest(hashlib.sha256((PLUGIN/"upstream.py").read_bytes()).hexdigest(),expected):
                raise RuntimeError("Bundled bridge source changed; deploy refused")
            with socket.socket() as s:
                if os.name == "nt":
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", self.port))
            if self.log.is_symlink():
                raise OSError("Refusing symlink for log")
            with self.log.open("wb") as out:
                self.process=subprocess.Popen([sys.executable,"-I","-B",str(PLUGIN/"worker.py"),"--port",str(self.port)],stdin=subprocess.PIPE,stdout=out,stderr=subprocess.STDOUT,cwd=PLUGIN)
                try:
                    self.process.stdin.write((hashlib.sha256(self.device.encode("ascii")).hexdigest()+"\n").encode())
                    self.process.stdin.close()
                except BrokenPipeError:
                    pass
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                status=self.status()
                if status["status"]!="starting":
                    return status
                time.sleep(.10)
            return self.status()

    def stop(self):
        with self.lock:
            proc=self.process
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)
            self.process=None
            return self.status()

    def restart(self):
        with self.lock:
            self.stop()
            return self.start()

    def logs(self):
        with self.lock:
            if not self.log.exists():
                return ""
            if self.log.is_symlink():
                raise OSError("Refusing symlink for log")
            with self.log.open("rb") as f:
                f.seek(0,2); f.seek(max(0,f.tell()-8192))
                return f.read(8192).decode("utf-8","replace")

class Dashboard(BaseHTTPRequestHandler):
    server_version="UOSLaunchpad/0.1"
    def log_message(self,*_): pass
    def setup(self):
        super().setup()
        self.connection.settimeout(5)
    def write(self, code, body, kind):
        self.send_response(code)
        for k,v in {
            "Content-Type":kind,"Content-Length":str(len(body)),"Cache-Control":"no-store",
            "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer",
            "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        }.items(): self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)
    def reply(self, code, value):
        self.write(code,json.dumps(value,separators=(",",":")).encode(),"application/json; charset=utf-8")
    def allowed_host(self):
        return self.headers.get("Host","")==self.server.host
    def authenticated(self):
        supplied=self.headers.get("X-Launchpad-Token","").encode("utf-8")
        return hmac.compare_digest(supplied,self.server.token.encode("ascii"))
    def do_GET(self):
        if not self.allowed_host():
            return self.reply(403,{"error":"Forbidden host"})
        files={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/style.css":("style.css","text/css")}
        if self.path in files:
            path,kind=files[self.path]
            raw=(ROOT/"web"/path).read_bytes()
            if self.path=="/":
                raw=raw.replace(b"__TOKEN__",self.server.token.encode("ascii"))
            return self.write(200,raw,kind+"; charset=utf-8")
        if not self.authenticated():
            return self.reply(401,{"error":"Local control token required"})
        m=self.server.manager
        if self.path=="/api/v1/service": return self.reply(200,m.status())
        if self.path=="/api/v1/logs": return self.reply(200,{"log":m.logs()})
        if self.path=="/api/v1/connection": return self.reply(200,{"url":m.url,"device_code":m.device,"test_message":"TEST"})
        return self.reply(404,{"error":"Unknown endpoint"})
    def do_POST(self):
        origin=self.headers.get("Origin")
        if not self.allowed_host() or (origin is not None and origin!="http://"+self.server.host):
            return self.reply(403,{"error":"Forbidden origin"})
        if not self.authenticated():
            return self.reply(401,{"error":"Local control token required"})
        if self.headers.get("Content-Length","0")!="0" or self.headers.get("Transfer-Encoding"):
            return self.reply(400,{"error":"Control requests do not accept a body"})
        m=self.server.manager
        action={"/api/v1/start":m.start,"/api/v1/stop":m.stop,"/api/v1/restart":m.restart}.get(self.path)
        if not action: return self.reply(404,{"error":"Unknown action"})
        try: return self.reply(200,action())
        except (RuntimeError,OSError,subprocess.SubprocessError):
            return self.reply(409,{"error":"Could not change service state. Check the port and bundled plugin."})

def make_server(port, bridge_port, state):
    server=ThreadingHTTPServer(("127.0.0.1",port),Dashboard)
    server.host=f"127.0.0.1:{server.server_port}"
    server.token=secrets.token_urlsafe(32)
    try:
        server.manager=Manager(state,bridge_port)
    except BaseException:
        server.server_close()
        raise
    return server

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8630)
    p.add_argument("--bridge-port",type=int,default=8631)
    p.add_argument("--state",type=Path,default=Path.home()/".uos-launchpad")
    p.add_argument("--open",action="store_true")
    a=p.parse_args()
    if a.port==a.bridge_port or not all(1024<=v<=65535 for v in (a.port,a.bridge_port)):
        p.error("Choose two distinct ports between 1024 and 65535")
    with make_server(a.port,a.bridge_port,a.state) as s:
        token_file=a.state.resolve()/"control-token"
        secure_text(token_file,s.token)
        def interrupted(*_): raise KeyboardInterrupt
        signal.signal(signal.SIGTERM,interrupted)
        url="http://"+s.host
        print("UOS Launchpad controls: "+url,flush=True)
        if a.open: webbrowser.open(url)
        try: s.serve_forever()
        except KeyboardInterrupt: pass
        finally:
            s.manager.stop()
            token_file.unlink(missing_ok=True)
if __name__=="__main__": main()
