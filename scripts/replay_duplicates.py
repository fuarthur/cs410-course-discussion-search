import hashlib
import json
from pathlib import Path

from search import DATA, METHODS, SearchIndex


BENCHMARK = Path(__file__).resolve().parents[1] / "web" / "benchmark.json"


def main():
    study = json.loads(BENCHMARK.read_text(encoding="utf-8"))["duplicates"]
    if sorted(METHODS) != sorted(study["methods"]):
        raise SystemExit("The search methods differ from the recorded study.")
    snapshot = DATA.read_bytes()
    if hashlib.sha256(snapshot).hexdigest() != study["collection_sha256"]:
        raise SystemExit("The discussion snapshot differs from the recorded study.")

    threads = json.loads(snapshot)
    candidates = {thread["question_id"] for thread in threads}
    cases = study["cases"]
    queries = {case["question_id"] for case in cases}
    if len(candidates) != study["candidates"] or len(cases) != study["queries"]:
        raise SystemExit("The candidate or query count differs from the recorded study.")
    if len(queries) != len(cases) or queries & candidates:
        raise SystemExit("Each query must be unique and outside the indexed collection.")
    targets = set()
    for case in cases:
        linked = candidates.intersection(case["all_targets"])
        if not linked or linked != set(case["targets"]):
            raise SystemExit(f"Check the target links for question {case['question_id']}.")
        targets.update(linked)
    if len(targets) != study["targets"]:
        raise SystemExit("The number of distinct target threads changed.")

    print(f"{len(queries)} queries, {len(candidates)} discussions, {len(targets)} linked originals")
    index = SearchIndex(threads)
    failed = False
    for method in METHODS:
        hits = 0
        for case in cases:
            results = index.search(case["title"], method, limit=len(candidates))
            rank = next((i for i, (thread, _) in enumerate(results, 1)
                         if thread["question_id"] in case["targets"]), 0)
            hits += 0 < rank <= 5
            recorded = case["ranks"][method]
            if rank != recorded:
                failed = True
                print(f"{method} Q{case['question_id']} ranked {rank or 'unreturned'}, "
                      f"recorded {recorded or 'unreturned'}")
        expected = study["methods"][method]["hits_at_5"]
        print(f"{method} top five: {hits}/{len(cases)} (recorded {expected}/{len(cases)})")
        if hits != expected:
            failed = True
    if failed:
        raise SystemExit("The live ranks or hit counts differ from the recorded study.")


if __name__ == "__main__":
    main()
