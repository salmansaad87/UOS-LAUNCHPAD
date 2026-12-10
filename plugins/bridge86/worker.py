"""Run the original bridge Handler on loopback only."""
import argparse
import re
import sys
import os
import socket
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from upstream import Handler, ThreadingHTTPServer

p = argparse.ArgumentParser()
p.add_argument("--port", type=int, required=True)
args = p.parse_args()
digest = sys.stdin.readline(100).strip()
if not re.fullmatch(r"[0-9a-f]{64}", digest):
    raise SystemExit("Missing device digest")
class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

with Server(("127.0.0.1", args.port), Handler) as server:
    server.device_digest = digest
    print(f"BRIDGE86 listening on 127.0.0.1:{args.port}", flush=True)
    server.serve_forever()
