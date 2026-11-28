"""Paired benchmark: real synthetic ingest and complete bounded verifier, no production data."""
import json, sqlite3, tempfile, statistics
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from tests.test_chatgpt_export import ChatGPTExportAdapterTest
from session_search.chatgpt_export import ingest_export
from session_search.corpus_store import CorpusPaths
from session_search.neon_materializer import _load_rows_for_sessions
from session_search import shard_integrity as m

SEP = "~branch-"
def candidate(all_routes, target_routes):
    families = {r[1] for r in target_routes if r[3] != "DIRECT"}
    families.update(r[1].split(SEP, 1)[0] for r in target_routes if r[6] == "chatgpt-export" and SEP in r[1])
    shas = {r[0] for r in target_routes}
    if families:
        for sha, sid, _, _, _, _, adapter in all_routes:
            if sid in families:
                shas.add(sha)
                continue
            if adapter != "chatgpt-export":
                continue
            pos = sid.find(SEP)
            while pos != -1:
                if sid[:pos] in families:
                    shas.add(sha)
                    break
                pos = sid.find(SEP, pos + 1)
    return shas, tuple(sorted(families))

def run(n, selected):
    original = m._chatgpt_family_closure_shas
    helper = ChatGPTExportAdapterTest()
    with tempfile.TemporaryDirectory(prefix="ss60-e2e-") as td:
        root = Path(td)
        source = helper.write_export(root, [helper.conversation(cid=f"family-{i:06}") for i in range(n)])
        corpus = root / "corpus"
        res = ingest_export(source, corpus)
        assert res["status"] == "COMPLETE",res["status"]
        with sqlite3.connect(CorpusPaths.from_root(corpus).db) as con:
            ids = tuple(r[0] for r in con.execute("SELECT session_id FROM sessions WHERE instr(session_id,'~branch-')>0 ORDER BY session_id LIMIT ?",(selected,)))
            assert len(ids) == selected
            sessions,messages = _load_rows_for_sessions(con, ids)
            total_routes = con.execute("SELECT count(*) FROM artifact_routes").fetchone()[0]
        shard = dict(provider="chatgpt",shard_id="chatgpt-0001",sessions=len(sessions),searchable_messages=len(messages),searchable_text_bytes=sum(len(r[6].encode()) for r in messages))
        def measure(label,fn):
            inner=[]
            def timed(a,b):
                start=perf_counter()
                try: return fn(a,b)
                finally: inner.append(perf_counter()-start)
            with patch.object(m,"_chatgpt_family_closure_shas",timed),patch.object(m,"_select_shard_assignment",return_value=(shard,ids,["chatgpt-export"])):
                start=perf_counter()
                receipt=m.verify_shard_source_integrity(corpus,provider="chatgpt",shard_id="chatgpt-0001")
                elapsed=perf_counter()-start
            assert receipt["status"]=="VERIFIED",receipt
            assert len(inner)==1
            return receipt,dict(algorithm=label,total_ms=elapsed*1000,helper_ms=inner[0]*1000)
        a,_=measure("old",original);b,_=measure("candidate",candidate);assert a==b
        trials=[]
        for i in range(5):
            order=[("old",original),("candidate",candidate)]
            if i%2: order.reverse()
            for label,fn in order:
                r,t=measure(label,fn);assert r==a
                trials.append(dict(pair=i,**t))
        summary={}
        for label in ("old","candidate"):
            summary[label]={k:statistics.median(x[k] for x in trials if x["algorithm"]==label) for k in ("total_ms","helper_ms")}
        print(json.dumps(dict(families=n,selected=selected,routes=total_routes,receipt=a,summary=summary,trials=trials),sort_keys=True),flush=True)

if __name__ == "__main__":
    run(160,80)
