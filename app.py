import json,threading,uuid,os,datetime,base64,hmac
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import engine
ENGINE=engine.OasisEngine() if os.environ.get('GATE_ENGINE')=='oasis' else engine.LiteEngine()  # swap point: ENGINE=ManagerEngine()
JOBS={}
if os.path.exists("/tmp/gate-last.json"): JOBS["last"]=json.load(open("/tmp/gate-last.json"))
PAGE=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"index.html"),encoding="utf-8").read()
def run(jid,drafts,aud):
    try:
        runs=ENGINE.evaluate(drafts,aud); r=engine.judge(drafts,runs); r["engine"]=ENGINE.name
        r["warning"]=True; JOBS[jid]={"status":"done","result":r}; JOBS["last"]={"status":"done","result":r}; open("/tmp/gate-last.json","w").write(json.dumps(JOBS["last"],ensure_ascii=False))
    except Exception as e: JOBS[jid]={"status":"error","error":str(e)[:300]}
    finally:
        SEM.release()
        while len(JOBS)>100: JOBS.pop(next(iter(JOBS)))
SEM=threading.BoundedSemaphore(2)
def authed(h):
    pw=os.environ.get("GATE_PASSWORD","")
    if not pw: return False  # fail closed: no password configured = no access
    t=h.headers.get("Authorization","")
    if not t.startswith("Basic "): return False
    try: u,_,p=base64.b64decode(t[6:]).decode().partition(":")
    except Exception: return False
    return hmac.compare_digest(p,pw)
class H(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("X-Robots-Tag","noindex, nofollow"); BaseHTTPRequestHandler.end_headers(self)
    @staticmethod
    def _strip(p):
        if p=="/simulate" or p.startswith("/simulate/") or p.startswith("/simulate?"): p=p[9:] or "/"
        return p if p.startswith("/") else "/"+p
    def _deny(self):
        self.send_response(401);self.send_header("WWW-Authenticate",'Basic realm="gate"');self.end_headers()
    def _j(self,o,c=200):
        b=json.dumps(o,ensure_ascii=False).encode();self.send_response(c);self.send_header("Content-Type","application/json; charset=utf-8");self.end_headers();self.wfile.write(b)
    def do_GET(self):
        self.path=self._strip(self.path)
        if not authed(self): return self._deny()
        if self.path.startswith("/api/job/"): return self._j(JOBS.get(self.path.split("/")[-1],{"status":"unknown"}))
        if self.path=="/api/defaults": return self._j({"segments":engine.DEFAULT_SEGMENTS})
        b=PAGE.encode();self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8");self.end_headers();self.wfile.write(b)
    def do_POST(self):
        self.path=self._strip(self.path)
        if not authed(self): return self._deny()
        if self.path!="/api/run": return self._j({"error":"nf"},404)
        try: ln=int(self.headers.get("Content-Length",""))
        except ValueError: return self._j({"error":"length required"},411)
        if ln<=0 or ln>65536: return self._j({"error":"bad size"},413)
        d=json.loads(self.rfile.read(ln))
        drafts=[x.strip()[:500] for x in d["drafts"] if x.strip()][:int(os.environ.get("GATE_MAX_DRAFTS","8"))]
        if len(drafts)<2: return self._j({"error":"need 2+ drafts"},400)
        a=d["audience"]; aud={"segments":[s for s in a["segments"] if s.strip()] or engine.DEFAULT_SEGMENTS,"n":max(1,min(int(a["n"]),int(os.environ.get("GATE_MAX_N","60")))),"rounds":max(1,min(int(a["rounds"]),int(os.environ.get("GATE_MAX_ROUNDS","4")))),"seeds":max(1,min(int(a["seeds"]),int(os.environ.get("GATE_MAX_SEEDS","3"))))}
        if not SEM.acquire(blocking=False): return self._j({"error":"busy, try again later"},429)
        jid=uuid.uuid4().hex[:8];JOBS[jid]={"status":"running"}
        threading.Thread(target=run,args=(jid,drafts,aud),daemon=True).start();self._j({"job":jid})
    def log_message(self,*a): pass
if __name__=="__main__": ThreadingHTTPServer((os.environ.get("HOST","127.0.0.1"),int(os.environ.get("PORT","8765"))),H).serve_forever()
