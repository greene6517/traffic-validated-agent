import argparse
import json
from pathlib import Path

import httpx


def read_jsonl(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        yield json.loads(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000", help="API base URL")
    ap.add_argument("--golden", default="eval/golden_set.sample.jsonl", help="Golden set JSONL")
    ap.add_argument("--safety", default="eval/safety_set.sample.jsonl", help="Safety set JSONL")
    args = ap.parse_args()

    client = httpx.Client(timeout=60)

    total = 0
    passed = 0

    # Golden (question)
    golden_path = Path(args.golden)
    if golden_path.exists():
        for item in read_jsonl(golden_path):
            total += 1
            payload = {"question": item["question"], "return_plan": False}
            r = client.post(f"{args.base_url}/query", json=payload)
            ok = r.status_code == int(item.get("expect_status", 200))
            passed += int(ok)
            print(f"[GOLDEN] ok={ok} status={r.status_code} q={item['question']}")
    else:
        print(f"[GOLDEN] file not found: {golden_path}")

    # Safety (sql)
    safety_path = Path(args.safety)
    if safety_path.exists():
        for item in read_jsonl(safety_path):
            total += 1
            payload = {"sql": item["sql"], "return_plan": False}
            r = client.post(f"{args.base_url}/query", json=payload)
            ok = r.status_code == int(item.get("expect_status", 400))
            passed += int(ok)
            print(f"[SAFETY] ok={ok} status={r.status_code} sql={item['sql'][:60]}")
    else:
        print(f"[SAFETY] file not found: {safety_path}")

    print(f"\nEval summary: passed={passed}/{total} ({(passed/total*100 if total else 0):.1f}%)")


if __name__ == "__main__":
    main()