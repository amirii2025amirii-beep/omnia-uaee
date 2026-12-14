import json,os,sys,urllib.request,urllib.error
def call(path,method="GET",payload=None):
 base=os.environ.get("JARVIS_SERVER_URL","").rstrip("/"); token=os.environ.get("JARVIS_GATEWAY_TOKEN","")
 if not base.startswith("https://"): raise SystemExit("Set JARVIS_SERVER_URL to https://...")
 if len(token)<32: raise SystemExit("Set JARVIS_GATEWAY_TOKEN (minimum 32 characters).")
 data=None if payload is None else json.dumps(payload).encode()
 req=urllib.request.Request(base+path,data=data,method=method,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
 try:
  with urllib.request.urlopen(req,timeout=20) as r: return json.loads(r.read())
 except urllib.error.HTTPError as e: raise SystemExit(f"HTTP {e.code}: {e.read().decode(errors='replace')}")
 except Exception as e: raise SystemExit(f"NETWORK_ERROR: {type(e).__name__}: {e}")
if __name__=="__main__":
 if len(sys.argv)<2 or sys.argv[1] not in ("health","agents","run"): raise SystemExit('Usage: python -m cloud.termux_client health|agents|run "objective"')
 cmd=sys.argv[1]
 if cmd=="health": result=call("/health")
 elif cmd=="agents": result=call("/v1/agents")
 else:
  if len(sys.argv)<3: raise SystemExit("run requires an objective")
  result=call("/v1/workflow","POST",{"objective":" ".join(sys.argv[2:])})
 print(json.dumps(result,ensure_ascii=False,indent=2))
