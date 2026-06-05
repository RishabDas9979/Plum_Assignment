import json
from pathlib import Path
from adjudicator import adjudicate


def load_json(p: str):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def run():
    base = Path(__file__).parent
    policy = load_json(base / "policy_terms.json")
    tests = load_json(base / "test_cases.json")["test_cases"]
    results = []
    ok = 0
    for t in tests:
        case_id = t.get("case_id")
        inp = t.get("input_data", {})
        expected = t.get("expected_output", {})
        out = adjudicate(inp, policy)
        match = True
        # compare decision and approved_amount when present
        if "decision" in expected and expected["decision"] != out.get("decision"):
            match = False
        if "approved_amount" in expected and int(expected["approved_amount"]) != int(out.get("approved_amount", 0)):
            match = False
        results.append({"case_id": case_id, "expected": expected, "actual": out, "pass": match})
        if match:
            ok += 1

    summary = {"total": len(tests), "passed": ok, "results": results}
    out_path = base / "test_results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Ran {len(tests)} tests: {ok} passed, results written to {out_path}")


if __name__ == "__main__":
    run()
