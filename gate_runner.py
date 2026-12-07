# OASIS runner: one seed. Usage: KF=<keyfile> python gate_runner.py cfg.json  -> prints JSON on last line
import asyncio,os,random,sqlite3,json,sys
from camel.models import ModelFactory
from camel.types import ModelPlatformType
import oasis
from oasis import ActionType,AgentGraph,LLMAction,ManualAction,SocialAgent,UserInfo
cfg=json.load(open(sys.argv[1])); drafts=cfg["drafts"]; seg=cfg["segments"]; N=cfg["n"]; R=cfg["rounds"]; seed=cfg["seed"]; db=cfg["db"]
random.seed(seed); K=len(drafts)
async def main():
    m=ModelFactory.create(model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL,model_type=cfg.get("model","openai/gpt-4o-mini"),api_key=open(os.environ["KF"]).read().strip(),url="https://openrouter.ai/api/v1")
    acts=[ActionType.LIKE_POST,ActionType.DISLIKE_POST,ActionType.CREATE_COMMENT,ActionType.DO_NOTHING]
    g=AgentGraph()
    for i in range(K):
        g.add_agent(SocialAgent(i,UserInfo(user_name=f"src{i}",name=f"src{i}",description="comedy channel account",profile=None,recsys_type="reddit"),agent_graph=g,model=m,available_actions=acts))
    for j in range(N):
        s=seg[j%len(seg)]
        g.add_agent(SocialAgent(K+j,UserInfo(user_name=f"u{K+j}",name=f"u{K+j}",description=f"Social media user: {s}. Likes only what genuinely makes them laugh or want to watch; dislikes cringe and hype; when commenting, say in one short sentence in the post's language what they felt.",profile=None,recsys_type="reddit"),agent_graph=g,model=m,available_actions=acts))
    if os.path.exists(db): os.remove(db)
    os.environ["OASIS_DB_PATH"]=db
    env=oasis.make(agent_graph=g,platform=oasis.DefaultPlatformType.REDDIT,database_path=db)
    await env.reset()
    await env.step({env.agent_graph.get_agent(i):ManualAction(ActionType.CREATE_POST,{"content":t}) for i,t in enumerate(drafts)})
    for r in range(R):
        await env.step({a:LLMAction() for i,a in env.agent_graph.get_agents() if i>=K})
    await env.close()
    c=sqlite3.connect(db); out=[]
    rows=list(c.execute("select post_id,num_likes,num_dislikes from post order by post_id"))[:K]
    for pid,lk,dl in rows:
        cm=[x[0] for x in c.execute("select content from comment where post_id=? and length(content)>3 limit 4",(pid,))]
        n=c.execute("select count(*) from comment where post_id=?",(pid,)).fetchone()[0]
        out.append({"likes":lk,"dislikes":dl,"comments":n,"sample":cm})
    print("RESULT:"+json.dumps(out,ensure_ascii=False))
asyncio.run(main())
