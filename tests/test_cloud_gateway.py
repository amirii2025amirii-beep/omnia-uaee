import json,os,subprocess,sys,tempfile,time,unittest,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class GatewayTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory(); cls.port=18765; cls.env=os.environ.copy()
  cls.env.update(JARVIS_GATEWAY_TOKEN="X"*48,JARVIS_GATEWAY_HOST="127.0.0.1",JARVIS_GATEWAY_PORT=str(cls.port),JARVIS_AUDIT_PATH=str(Path(cls.tmp.name)/"audit.jsonl"))
  cls.proc=subprocess.Popen([sys.executable,"-m","cloud.server"],cwd=ROOT,env=cls.env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  cls.base=f"http://127.0.0.1:{cls.port}"
  for _ in range(50):
   try: urllib.request.urlopen(cls.base+"/health",timeout=.2).read(); break
   except Exception: time.sleep(.1)
  else: raise RuntimeError("Gateway failed to start")
 @classmethod
 def tearDownClass(cls):
  cls.proc.terminate(); cls.proc.wait(timeout=5); cls.tmp.cleanup()
 def call(self,path,method="GET",token=None,payload=None):
  data=None if payload is None else json.dumps(payload).encode(); headers={}
  if token: headers["Authorization"]="Bearer "+token
  req=urllib.request.Request(self.base+path,data=data,method=method,headers=headers)
  try:
   with urllib.request.urlopen(req,timeout=2) as r: return r.status,json.loads(r.read())
  except urllib.error.HTTPError as e: return e.code,json.loads(e.read())
 def test_health(self): self.assertEqual(self.call("/health")[0],200)
 def test_auth(self): self.assertEqual(self.call("/v1/agents")[0],401)
 def test_agents(self): self.assertEqual(self.call("/v1/agents",token="X"*48)[0],200)
 def test_workflow_audit(self):
  code,body=self.call("/v1/workflow","POST","X"*48,{"objective":"test"})
  self.assertEqual(code,200); self.assertEqual(len(body["agents"]),3)
  self.assertTrue((Path(self.tmp.name)/"audit.jsonl").exists())
 def test_extra_fields(self):
  code,_=self.call("/v1/workflow","POST","X"*48,{"objective":"test","shell":"id"})
  self.assertEqual(code,400)
if __name__=="__main__": unittest.main()
