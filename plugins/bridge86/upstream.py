"""UOS AI Bridge free, synthetic-only Android connectivity pilot.
No external model calls, storage, or user data logging.
"""
import hashlib, hmac, json, os, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROFILES = [
    {"id":"lumina_identity","format":"companion-identity-v1","name":"Lumina","greeting":"Lumina connectivity test.","accent":"#F1CF85","portrait":"lumina"},
    {"id":"magnafisa_identity","format":"companion-identity-v1","name":"MAGNAFISA","greeting":"MAGNAFISA connectivity test.","accent":"#E2B7FA","portrait":"magnafisa"},
]
REPLY = "Connection successful. This is a synthetic test, not an AI response."
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def setup(self):
        super().setup()
        self.connection.settimeout(12)
    def log_message(self, *args):
        pass
    def send_json(self, status, value):
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def run(self):
        try:
            if self.command == "GET" and self.path == "/v1/health":
                return self.send_json(200, {"ok":True})
            header = self.headers.get("Authorization", "")
            if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", header) or not hmac.compare_digest(hashlib.sha256(header[7:].encode("ascii")).hexdigest(), self.server.device_digest):
                return self.send_json(401, {"error":"Invalid device code"})
            if self.path == "/v1/identities" and self.command == "GET":
                return self.send_json(200, {"identities":PROFILES})
            if self.path == "/v1/memory":
                if self.command == "GET":
                    return self.send_json(200, {"revision":0,"text":""})
                return self.send_json(403, {"error":"Notebook upload disabled in free connectivity test"})
            match = re.fullmatch(r"/v1/chat/([a-z][a-z0-9_-]{0,39})", self.path)
            if match and match[1] in {p["id"] for p in PROFILES}:
                if self.command == "GET":
                    return self.send_json(200, {"messages":[]})
                if self.command == "POST":
                    if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
                        return self.send_json(415, {"error":"Use JSON"})
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 150000:
                        return self.send_json(413, {"error":"Body too large or empty"})
                    data = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(data, dict):
                        return self.send_json(400, {"error":"Expected JSON object"})
                    if data.get("snapshot") is not None or data.get("include_notebook") is True:
                        return self.send_json(403, {"error":"Camera and notebook uploads disabled"})
                    if not isinstance(data.get("message"), str) or data["message"].strip().upper() != "TEST":
                        return self.send_json(400, {"error":"Send only TEST during connectivity trial"})
                    return self.send_json(200, {"reply":REPLY,"messages":[{"role":"user","content":"TEST"},{"role":"assistant","content":REPLY}]})
            return self.send_json(404, {"error":"Unknown route"})
        except (ValueError, UnicodeError):
            self.send_json(400, {"error":"Invalid data"})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
    do_GET = do_POST = do_PUT = run

if __name__ == "__main__":
    digest = os.environ.get("DUO_DEVICE_SHA256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise SystemExit("Configure DUO_DEVICE_SHA256 before starting")
    with ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Handler) as http:
        http.device_digest = digest
        http.serve_forever()
