"""Launchpad local integration plugin: one JSON result per invocation."""
import argparse, json, sys, urllib.error, urllib.request
from pathlib import Path
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("status","start","stop","restart","logs","connection"))
    ap.add_argument("--port",type=int,default=8630)
    ap.add_argument("--state",type=Path,default=Path.home()/".uos-launchpad")
    a=ap.parse_args()
    routes={"status":"service","logs":"logs","connection":"connection"}
    try:
        token=(a.state/"control-token").read_text().strip()
        req=urllib.request.Request(f"http://127.0.0.1:{a.port}/api/v1/{routes.get(a.action,a.action)}",
                                   headers={"X-Launchpad-Token":token},method="GET" if a.action in routes else "POST")
        with urllib.request.urlopen(req,timeout=9) as r:
            print(json.dumps(json.load(r),separators=(",",":")))
        return 0
    except (OSError,ValueError) as e:
        print(json.dumps({"error":"Launchpad unavailable or request rejected.","status":getattr(e,"code",None)}))
        return 1
if __name__=="__main__": sys.exit(main())
