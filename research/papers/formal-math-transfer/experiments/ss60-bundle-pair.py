import json,tempfile,statistics
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from session_search import neon_materializer as m, shard_bundle as b
from session_search.chatgpt_export import ingest_export
from tests.test_chatgpt_export import ChatGPTExportAdapterTest

def run(n):
    with tempfile.TemporaryDirectory(prefix="bundle60-bench-") as td:
        root=Path(td); corpus=root/"corpus"; f=ChatGPTExportAdapterTest()
        source=f.write_export(root,[f.conversation(cid=f"synthetic-{i:05}") for i in range(n)])
        assert ingest_export(source,corpus)["status"]=="COMPLETE"
        def measure(mode,idx):
            dst=root/f"{mode}-{idx}"; original=m.verify_corpus; audits=[]
            def audit(*a,**k):
                t=perf_counter()
                try:return original(*a,**k)
                finally:audits.append(perf_counter()-t)
            t=perf_counter()
            with patch.object(m,"verify_corpus",side_effect=audit):
                if mode=="old":
                    dst.mkdir()
                    summaries=[]
                    for name in ("a.zip","b.zip"):
                        path=dst/name
                        x=b.build_bundle(corpus,provider="chatgpt",shard_id="chatgpt-0001",output_path=path)
                        assert x==b.verify_bundle(path)
                        summaries.append(x)
                    assert summaries[0]==summaries[1]
                    receipt=summaries[0]
                else:
                    receipt=b.build_bundle_pair(corpus,provider="chatgpt",shard_id="chatgpt-0001",output_dir=dst)["bundle"]
                elapsed=perf_counter()-t
            assert len(audits)==(2 if mode=="old" else 1)
            import shutil
            shutil.rmtree(dst)
            return receipt,dict(mode=mode,pair=idx,total_ms=elapsed*1000,audit_ms=sum(audits)*1000,audit_count=len(audits))
        expected,_=measure("old",-1); observed,_=measure("pair",-1); assert expected==observed
        samples=[]
        for i in range(5):
            for mode in (("old","pair") if i%2==0 else ("pair","old")):
                receipt,row=measure(mode,i); assert receipt==expected; samples.append(row)
        print(json.dumps(dict(families=n,receipt=expected,samples=samples,medians={mode:{k:statistics.median(r[k] for r in samples if r["mode"]==mode) for k in ("total_ms","audit_ms")} for mode in ("old","pair")})),flush=True)
if __name__=="__main__":
    import sys
    run(int(sys.argv[1]))
