import hashlib,hmac,json,os,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
LOCK=threading.Lock()
def audit(event,details):
 p=Path(os.environ.get("JARVIS_AUDIT_PATH","/var/lib/jarvis/audit.jsonl")); p.parent.mkdir(parents=True,exist_ok=True)
 row={"ts":int(time.time()),"event":event,"details":details}; raw=json.dumps(row,ensure_ascii=False,sort_keys=True).encode()
 row["sha256"]=hashlib.sha256(raw).hexdigest()
 with LOCK:
  with p.open("a",encoding="utf-8") as f: f.write(json.dumps(row,ensure_ascii=False)+"\n")
class Handler(BaseHTTPRequestHandler):
 server_version="JARVIS-Gateway/0.4"; rates={}; rate_lock=threading.Lock()
 def log_message(self,fmt,*args): print("gateway",self.address_string(),fmt%args)
 def reply(self,status,obj):
  b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status)
  self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.send_header("Cache-Control","no-store")
  self.end_headers(); self.wfile.write(b)
 def auth(self):
  token=os.environ.get("JARVIS_GATEWAY_TOKEN","")
  if len(token)<32: self.reply(503,{"error":"GATEWAY_TOKEN_NOT_CONFIGURED"}); return False
  if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+token): self.reply(401,{"error":"UNAUTHORIZED"}); return False
  return True
 def rate_ok(self):
  now=time.time(); key=self.client_address[0]
  with self.rate_lock:
   hits=[t for t in self.rates.get(key,[]) if now-t<60]
   if len(hits)>=30: self.rates[key]=hits; return False
   hits.append(now); self.rates[key]=hits
  return True
 def do_GET(self):
  if self.path=="/health": self.reply(200,{"status":"READY","service":"jarvis-cloud-gateway","version":"0.4","model_providers":"NOT_CONFIGURED"}); return
  if not self.auth(): return
  if not self.rate_ok(): self.reply(429,{"error":"RATE_LIMITED"}); return
  if self.path=="/v1/agents":
   self.reply(200,{"agents":[{"id":"research","role":"Research"},{"id":"analyst","role":"Analysis"},{"id":"verifier","role":"Verification"}]}); return
  self.reply(404,{"error":"NOT_FOUND"})
 def do_POST(self):
  if self.path!="/v1/workflow": self.reply(404,{"error":"NOT_FOUND"}); return
  if not self.auth(): return
  if not self.rate_ok(): self.reply(429,{"error":"RATE_LIMITED"}); return
  try: n=int(self.headers.get("Content-Length","0"))
  except ValueError: self.reply(400,{"error":"INVALID_CONTENT_LENGTH"}); return
  if n<1 or n>8192: self.reply(413,{"error":"BODY_SIZE_INVALID"}); return
  try: obj=json.loads(self.rfile.read(n).decode())
  except Exception: self.reply(400,{"error":"INVALID_JSON"}); return
  if not isinstance(obj,dict) or set(obj)!={"objective"}: self.reply(400,{"error":"EXPECTED_OBJECTIVE_ONLY"}); return
  goal=obj["objective"]
  if not isinstance(goal,str) or not goal.strip() or len(goal)>2000: self.reply(400,{"error":"OBJECTIVE_INVALID"}); return
  audit("workflow.completed",{"objective_sha256":hashlib.sha256(goal.encode()).hexdigest(),"agents":["research","analyst","verifier"]})
  self.reply(200,{"status":"COMPLETED","runtime":"deterministic_local_demo","agents":[
   {"agent_id":"research","status":"COMPLETED","output":"Research questions: source, date, scope, counter-evidence. Objective: "+goal[:500]},
   {"agent_id":"analyst","status":"COMPLETED","output":"Separate claims from observations; preserve unknowns."},
   {"agent_id":"verifier","status":"COMPLETED","output":"External truth is not verified by this demo; unsupported claims remain UNKNOWN."}]})
if __name__=="__main__":
 host=os.environ.get("JARVIS_GATEWAY_HOST","127.0.0.1")
 if host not in ("127.0.0.1","0.0.0.0"): raise SystemExit("Invalid bind host")
 port=int(os.environ.get("JARVIS_GATEWAY_PORT","8765"))
 print(f"JARVIS gateway listening on {host}:{port}")
 ThreadingHTTPServer((host,port),Handler).serve_forever()
