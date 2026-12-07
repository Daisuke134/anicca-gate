"""Swappable engine. Replace OasisEngine with ManagerEngine after the manager passes validation."""
import json,os,subprocess,tempfile,concurrent.futures as cf
PY=os.environ.get("GATE_PY","/tmp/v311/bin/python")
HERE=os.path.dirname(os.path.abspath(__file__))
DEFAULT_SEGMENTS=["a stressed office worker in Tokyo","a college student","a new parent short on sleep","a remote freelancer","a retiree","a gamer who mocks trends","a stand-up comedy fan","a person who dislikes AI content"]
def _keyfile():
    """Key comes from env GATE_KEYFILE (path) or OPENROUTER_API_KEY (hosting secret, written to a 0600 temp file, never logged)."""
    if os.environ.get("GATE_KEYFILE"): return os.environ["GATE_KEYFILE"]
    fd,p=tempfile.mkstemp(prefix=".gate-key-"); os.write(fd,os.environ["OPENROUTER_API_KEY"].encode()); os.close(fd); return p
def _api_key():
    """Key kept in memory for the lite engine: no file is written."""
    if os.environ.get("OPENROUTER_API_KEY"): return os.environ["OPENROUTER_API_KEY"].strip()
    return open(os.environ["GATE_KEYFILE"]).read().strip()
class Engine:
    name="base"
    def evaluate(self,drafts,audience): raise NotImplementedError
class OasisEngine(Engine):
    name="oasis"
    def _one(self,drafts,aud,seed):
        d=tempfile.mkdtemp(); cfgp=os.path.join(d,"c.json")
        json.dump({"drafts":drafts,"segments":aud["segments"],"n":aud["n"],"rounds":aud["rounds"],"seed":seed,"db":os.path.join(d,"o.db")},open(cfgp,"w"))
        p=subprocess.run([PY,os.path.join(HERE,"gate_runner.py"),cfgp],capture_output=True,text=True,cwd=d,env={**os.environ,"KF":_keyfile()},timeout=900)
        for l in p.stdout.splitlines()[::-1]:
            if l.startswith("RESULT:"): return json.loads(l[7:])
        raise RuntimeError("runner failed: "+p.stderr[-300:])
    def evaluate(self,drafts,audience):
        seeds=range(1,audience["seeds"]+1)
        with cf.ThreadPoolExecutor(int(os.environ.get('GATE_PARALLEL',len(seeds)))) as ex: runs=list(ex.map(lambda s:self._one(drafts,audience,s),seeds))
        return runs
class LiteEngine(Engine):
    """No OASIS. One LLM call per synthetic persona rates all drafts 1-10 with a one-line reaction. Low memory; runs on a 512MB free host."""
    name="lite"
    URL="https://openrouter.ai/api/v1/chat/completions"
    def _persona(self,drafts,seg,seed):
        import urllib.request,random,re
        order=list(range(len(drafts))); random.Random(hash((seed,seg))).shuffle(order)
        listing="\n".join(f"{n+1}. {drafts[i]}" for n,i in enumerate(order))
        prompt=("You are a social media user: "+seg+". Rate each announcement/joke draft below from 1 (cringe, would scroll past) to 10 (would genuinely laugh or click). Be honest and varied; do not rate everything high. "
                "Reply ONLY with JSON: a list of objects {\"n\":<number>,\"rating\":<1-10>,\"reaction\":\"<one short sentence in the draft's language>\"}.\n\n"+listing)
        body=json.dumps({"model":os.environ.get("GATE_MODEL","openai/gpt-4o-mini"),"temperature":1.0,"messages":[{"role":"user","content":prompt}]}).encode()
        req=urllib.request.Request(self.URL,data=body,headers={"Authorization":"Bearer "+_api_key(),"Content-Type":"application/json"})
        txt=json.load(urllib.request.urlopen(req,timeout=60))["choices"][0]["message"]["content"]
        m=re.search(r"\[.*\]",txt,re.S); arr=json.loads(m.group(0)); out={}
        for o in arr:
            k=int(o["n"])
            if not 1<=k<=len(order) or order[k-1] in out: raise ValueError("bad index")
            out[order[k-1]]=(max(1,min(10,int(o["rating"]))),str(o.get("reaction",""))[:120])
        return out
    def evaluate(self,drafts,audience):
        K=len(drafts); runs=[]
        for seed in range(1,audience["seeds"]+1):
            segs=[audience["segments"][j%len(audience["segments"])] for j in range(audience["n"])]
            with cf.ThreadPoolExecutor(4) as ex: res=list(ex.map(lambda s:self._safe(drafts,s,seed),segs))
            if sum(1 for r in res if r)<0.8*len(res): raise RuntimeError("too many persona calls failed; no result")
            run=[]
            for i in range(K):
                rs=[r[i] for r in res if r and i in r]
                run.append({"likes":sum(1 for a,_ in rs if a>=7),"dislikes":sum(1 for a,_ in rs if a<=3),"comments":0,"score":sum(a-5 for a,_ in rs),"sample":[t for _,t in rs if t][:4]})
            runs.append(run)
        return runs
    def _safe(self,drafts,seg,seed):
        try: return self._persona(drafts,seg,seed)
        except Exception: return None
def judge(drafts,runs):
    """Gate rule (proposal v1). score = likes + comments - 3*dislikes, summed over seeds.
    PASS only the single best draft, and only if ALL hold:
      (a) best score >= 1.2 x median score of all drafts
      (b) best is rank 1 in at least 2 of the seeds (or the only seed)
      (c) dislikes <= 10% of (likes+dislikes) for that draft
    Everything else: REWRITE. Pass means 'worth showing to real people', never 'will win'."""
    K=len(drafts); per=[[r[i].get("score",r[i]["likes"]+r[i]["comments"]-3*r[i]["dislikes"]) for i in range(K)] for r in runs]
    tot=[sum(p[i] for p in per) for i in range(K)]
    srt=sorted(tot); med=srt[K//2] if K%2 else (srt[K//2-1]+srt[K//2])/2
    best=max(range(K),key=lambda i:tot[i])
    wins=sum(1 for p in per if max(range(K),key=lambda i:p[i])==best)
    lk=sum(r[best]["likes"] for r in runs); dl=sum(r[best]["dislikes"] for r in runs)
    a=tot[best]>0 and tot[best]>=med+0.2*abs(med); b=wins>=min(2,len(runs)); c=(lk+dl>0 and dl/(lk+dl)<=0.10)
    out=[]
    for i,t in enumerate(drafts):
        out.append({"text":t,"score":tot[i],"likes":sum(r[i]["likes"] for r in runs),"dislikes":sum(r[i]["dislikes"] for r in runs),"comments":sum(r[i]["comments"] for r in runs),
                    "sample":[x for r in runs for x in r[i]["sample"]][:4],"pass":(i==best and a and b and c)})
    return {"drafts":out,"best":best,"checks":{"a_vs_median":a,"b_seed_wins":b,"c_dislike_share":c},"median":med,"seed_wins":wins}
