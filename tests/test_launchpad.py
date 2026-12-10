import json, os, re, socket, subprocess, sys, tempfile, threading, unittest
import urllib.error, urllib.request
from pathlib import Path
import launchpad

def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

class LaunchpadTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.state=Path(self.tmp.name)
        self.s=launchpad.make_server(0,port(),self.state)
        launchpad.secure_text(self.state/"control-token",self.s.token)
        self.th=threading.Thread(target=self.s.serve_forever,daemon=True)
        self.th.start()
        self.base="http://"+self.s.host
    def tearDown(self):
        self.s.manager.stop()
        self.s.shutdown()
        self.s.server_close()
        self.th.join(timeout=2)
        self.tmp.cleanup()
    def request(self,path,method="GET",auth=True,base=None,headers=None,data=None):
        h={"X-Launchpad-Token":self.s.token} if auth else {}
        h.update(headers or {})
        r=urllib.request.Request((base or self.base)+path,method=method,headers=h,data=data)
        try: response=urllib.request.urlopen(r,timeout=10)
        except urllib.error.HTTPError as e: response=e
        with response:
            b=response.read()
            return response.code,b,response.headers
    def call(self,path,method="GET",expected=200,**kwargs):
        code,data,_=self.request(path,method,**kwargs)
        self.assertEqual(code,expected,data)
        return json.loads(data)

    def test_dashboard_and_control_boundaries(self):
        code,body,headers=self.request("/",auth=False)
        self.assertEqual(code,200)
        self.assertIn(b"UOS Launchpad",body)
        self.assertIn(b"Deploy",body)
        self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(self.request("/app.js",auth=False)[0],200)
        self.call("/api/v1/service",auth=False,expected=401)
        self.call("/api/v1/connection",auth=False,expected=401)
        self.call("/api/v1/start","POST",401,auth=False)
        self.call("/api/v1/start","POST",403,headers={"Origin":"https://invalid.example"})
        self.call("/api/v1/start","POST",403,headers={"Host":"another.example"})
        self.call("/api/v1/start","POST",400,data=b"{}")
        self.assertEqual(self.call("/api/v1/service")["status"],"stopped")

    def test_deploy_health_restart_and_plugin(self):
        if os.name!="nt":
            self.assertEqual((self.state/"android-device-code").stat().st_mode & 0o777,0o600)
        first=self.call("/api/v1/start","POST")
        self.assertEqual(first["status"],"healthy")
        self.assertEqual(self.call("/api/v1/start","POST")["pid"],first["pid"])
        self.assertIn("listening",self.call("/api/v1/logs")["log"])
        second=self.call("/api/v1/restart","POST")
        self.assertEqual(second["status"],"healthy")
        self.assertNotEqual(second["pid"],first["pid"])
        p=subprocess.run([sys.executable,"plugin.py","status","--port",str(self.s.server_port),"--state",str(self.state)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout)["status"],"healthy")
        p=subprocess.run([sys.executable,"plugin.py","stop","--port",str(self.s.server_port),"--state",str(self.state)],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(p.stdout)["status"],"stopped")
        self.assertIsNone(self.s.manager.process)

    def test_bridge_accepts_only_authenticated_synthetic_traffic(self):
        self.call("/api/v1/start","POST")
        connection=self.call("/api/v1/connection")
        code=connection["device_code"]
        self.assertRegex(code,r"^[A-Za-z0-9_-]{43}$")
        base=connection["url"]
        self.assertTrue(self.call("/v1/health",base=base,auth=False)["ok"])
        self.call("/v1/identities",base=base,auth=False,expected=401)
        h={"Authorization":"Bearer "+code,"Content-Type":"application/json"}
        def post(payload,expected):
            return self.call("/v1/chat/lumina_identity","POST",expected,auth=False,base=base,headers=h,data=json.dumps(payload).encode())
        self.assertIn("synthetic",post({"message":"TEST"},200)["reply"])
        post({"message":"other"},400)
        post({"message":"TEST","snapshot":"test"},403)
        post({"message":"TEST","include_notebook":True},403)
        self.assertNotIn(code,self.call("/api/v1/logs")["log"])

    def test_port_conflict_does_not_take_over_other_service(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1",self.s.manager.port))
            other.listen()
            self.call("/api/v1/start","POST",409)
        self.assertEqual(self.call("/api/v1/service")["status"],"stopped")

if __name__=="__main__": unittest.main()
