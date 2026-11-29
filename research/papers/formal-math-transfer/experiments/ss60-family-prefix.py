"""Research only. Compare actual current closure with a candidate; synthetic input."""
from itertools import product, combinations
from time import perf_counter
from session_search.shard_integrity import _chatgpt_family_closure_shas as reference

SEP = "~branch-"

def candidate(all_routes, target_routes):
    families = {r[1] for r in target_routes if r[3] != "DIRECT"}
    families.update(r[1].split(SEP, 1)[0] for r in target_routes
                    if r[6] == "chatgpt-export" and SEP in r[1])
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

def row(i, sid, state="DIRECT", adapter="chatgpt-export"):
    return (str(i), sid, "projected", state, "fixture", "v1", adapter)

# Every subset of a small family universe, including empty and nested delimiter names.
ids = ["", "a", "b", "~branch-", "a~branch-b", "a~branch-b~branch-c", "ab", "a~branch-", "a~branch-b~branch-"]
all_rows = [row(i, s, state, adapter)
            for i, (s, state, adapter) in enumerate(product(ids, ["DIRECT", "BRANCH_MATCH"], ["chatgpt-export", "speed-booster-export"]))]
cases = 0
for k in range(4):
    for combo in combinations(range(len(all_rows)), k):
        target = [all_rows[i] for i in combo]
        assert reference(all_rows, target) == candidate(all_rows, target)
        cases += 1
assert reference([], []) == candidate([], [])
print("EXHAUSTIVE_PARITY", cases, "target subsets; repeated markers, empty ID, non-export adapter, direct/non-direct")
# Force worst-case no-prefix path; count candidate delimiter positions and old scan opportunities.
for n in (200, 1000, 3000):
    targets = [row(i, f"family-{i}", "BRANCH_MATCH") for i in range(n)]
    others = [row(n+i, f"unmatched-{i}~branch-tail") for i in range(n)]
    all_rows = targets + others
    t = perf_counter(); want = reference(all_rows, targets); old = perf_counter() - t
    t = perf_counter(); got = candidate(all_rows, targets); new = perf_counter() - t
    assert want == got
    print({"families":n,"rows":2*n,"old_negative_prefix_checks":n*n,
           "candidate_negative_prefix_checks":n,"old_ms":round(old*1000,3),"new_ms":round(new*1000,3)})
