"""Synthetic same-membership recovery benchmark, compare exact former function."""
import importlib.util
import json
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from session_search import accepted_membership as m, corpus_store as c
from session_search.chatgpt_export import ingest_export
from tests.test_chatgpt_export import ChatGPTExportAdapterTest

spec = importlib.util.spec_from_file_location("session_search.legacy_membership", Path(__file__).with_name("legacy.py"))
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)

def run(n):
    with tempfile.TemporaryDirectory(prefix="rederive59-bench-") as td:
        root = Path(td)
        corpus = root / "corpus"
        fixture = ChatGPTExportAdapterTest()
        source = fixture.write_export(root, [fixture.conversation(cid=f"synthetic-{i:05}") for i in range(n)])
        assert ingest_export(source, corpus)["status"] == "COMPLETE"
        snapshot = m.capture_accepted_membership(corpus, scope="synthetic")
        before = c.semantic_snapshot(corpus)
        def measure(mode, pair):
            rebuilds = []
            original = c._populate_projection_from_entries
            def observe(paths, target, entries, *args, **kwargs):
                rebuilds.append(len(entries))
                return original(paths, target, entries, *args, **kwargs)
            with patch.object(c, "_populate_projection_from_entries", side_effect=observe), patch.object(legacy, "_populate_projection_from_entries", side_effect=observe), patch.object(m, "_populate_projection_from_entries", side_effect=observe):
                start = perf_counter()
                receipt = (legacy if mode == "old" else m).rederive_session_delta(corpus, snapshot, scope="synthetic")
                elapsed = perf_counter() - start
            assert len(rebuilds) == (2 if mode == "old" else 1)
            assert receipt["status"] == "REDERIVED"
            assert receipt["added"] == receipt["changed"] == receipt["removed"] == []
            return receipt, dict(mode=mode, pair=pair, elapsed_ms=elapsed*1000, rebuilds=len(rebuilds), replayed_artifacts=sum(rebuilds))
        reference, _ = measure("old", -1)
        receipt, _ = measure("new", -1)
        assert reference == receipt
        rows = []
        for i in range(5):
            for mode in (("old", "new") if i % 2 == 0 else ("new", "old")):
                receipt, row = measure(mode, i)
                assert receipt == reference
                rows.append(row)
        assert c.semantic_snapshot(corpus) == before
        print(json.dumps(dict(families=n, accepted_artifacts=len(snapshot["members"]), samples=rows, medians={mode:statistics.median(row["elapsed_ms"] for row in rows if row["mode"]==mode) for mode in ("old","new")})), flush=True)

if __name__=="__main__":
    run(int(sys.argv[1]))
