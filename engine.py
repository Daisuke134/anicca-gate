"""Swappable engine. Replace OasisEngine with ManagerEngine after the manager passes validation."""
import json,os,subprocess,tempfile,concurrent.futures as cf
PY=os.environ.get("GATE_PY","/tmp/v311/bin/python")
HERE=os.path.dirname(os.path.abspath(__file__))
DEFAULT_SEGMENTS=["a stressed office worker in Tokyo","a college student","a new parent short on sleep","a remote freelancer","a retiree","a gamer who mocks trends","a stand-up comedy fan","a person who dislikes AI content"]
def _keyfile():
    """Key comes from env GATE_KEYFILE (path) or OPENROUTER_API_KEY (hosting secret, written to a 0600 temp file, never logged)."""
    if os.environ.get("GATE_KEYFILE"): return os.environ["GATE_KEYFILE"]
    p="/tmp/.gate-key"; fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600); os.write(fd,os.environ["OPENROUTER_API_KEY"].encode()); os.close(fd); return p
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
def judge(drafts,runs):
    """Gate rule (proposal v1). score = likes + comments - 3*dislikes, summed over seeds.
    PASS only the single best draft, and only if ALL hold:
      (a) best score >= 1.2 x median score of all drafts
      (b) best is rank 1 in at least 2 of the seeds (or the only seed)
      (c) dislikes <= 10% of (likes+dislikes) for that draft
    Everything else: REWRITE. Pass means 'worth showing to real people', never 'will win'."""
    K=len(drafts); per=[[r[i]["likes"]+r[i]["comments"]-3*r[i]["dislikes"] for i in range(K)] for r in runs]
    tot=[sum(p[i] for p in per) for i in range(K)]
    srt=sorted(tot); med=srt[K//2] if K%2 else (srt[K//2-1]+srt[K//2])/2
    best=max(range(K),key=lambda i:tot[i])
    wins=sum(1 for p in per if max(range(K),key=lambda i:p[i])==best)
    lk=sum(r[best]["likes"] for r in runs); dl=sum(r[best]["dislikes"] for r in runs)
    a=tot[best]>=1.2*med; b=wins>=min(2,len(runs)); c=(dl/(lk+dl)<=0.10) if lk+dl else True
    out=[]
    for i,t in enumerate(drafts):
        out.append({"text":t,"score":tot[i],"likes":sum(r[i]["likes"] for r in runs),"dislikes":sum(r[i]["dislikes"] for r in runs),"comments":sum(r[i]["comments"] for r in runs),
                    "sample":[x for r in runs for x in r[i]["sample"]][:4],"pass":(i==best and a and b and c)})
    return {"drafts":out,"best":best,"checks":{"a_vs_median":a,"b_seed_wins":b,"c_dislike_share":c},"median":med,"seed_wins":wins}
