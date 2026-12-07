"""Run one model on the held-out set through the gateway and record every request. Standard library only.

Used for both quality and load:
  quality  python pipeline/evaluate.py --model ft                      (full test set, concurrency 4)
  load     python pipeline/evaluate.py --model ft --concurrency 16 --limit 800 --tag load-c16

Writes results/raw/<run>.jsonl (one line per request: id, gold, raw reply, prediction, latency,
tokens, status) and results/raw/<run>.meta.json (model, concurrency, wall clock, versions). The raw
files are committed; pipeline/report.py turns them into the tables.

Reads the gateway URL and key from GATEWAY_URL / GATEWAY_KEY, or on the host from /opt/w2/state/key-bench.
"""
import argparse, concurrent.futures as cf, datetime, json, os, pathlib, platform, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from prompt import build_messages, normalise_prediction  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True, help="gateway model name: base, ft or gemini")
ap.add_argument("--data", default="data/test.jsonl")
ap.add_argument("--labels", default="data/labels.json")
ap.add_argument("--limit", type=int, default=0, help="first N rows only; 0 = all")
ap.add_argument("--concurrency", type=int, default=4)
ap.add_argument("--max-tokens", type=int, default=16)
ap.add_argument("--timeout", type=float, default=120)
ap.add_argument("--tag", default="quality")
ap.add_argument("--out", default="results/raw")
args = ap.parse_args()

url = os.environ.get("GATEWAY_URL", "http://127.0.0.1:4000").rstrip("/") + "/v1/chat/completions"
key = os.environ.get("GATEWAY_KEY")
if not key and pathlib.Path("/opt/w2/state/key-bench").exists():
    key = pathlib.Path("/opt/w2/state/key-bench").read_text().strip()
if not key:
    sys.exit("set GATEWAY_KEY (a gateway virtual key, never a vendor key)")

labels = json.loads(pathlib.Path(args.labels).read_text())
rows = [json.loads(l) for l in pathlib.Path(args.data).read_text(encoding="utf-8").splitlines() if l.strip()]
if args.limit:
    rows = rows[: args.limit]


def call(row):
    body = json.dumps({"model": args.model, "messages": build_messages(row["text"], labels),
                       "temperature": 0, "max_tokens": args.max_tokens}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    t0 = time.perf_counter()
    rec = {"id": row["id"], "gold": row["label"], "model": args.model}
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as r:
            data = json.loads(r.read())
        raw = (data["choices"][0]["message"].get("content") or "")
        usage = data.get("usage") or {}
        rec.update(status=200, raw=raw, pred=normalise_prediction(raw, labels),
                   prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"),
                   response_cost=(r.headers.get("x-litellm-response-cost")))
    except urllib.error.HTTPError as e:
        rec.update(status=e.code, raw=None, pred="invalid", error=e.read()[:300].decode(errors="replace"))
    except Exception as e:  # timeouts, connection resets
        rec.update(status=0, raw=None, pred="invalid", error=f"{type(e).__name__}: {e}"[:300])
    rec["latency_s"] = round(time.perf_counter() - t0, 4)
    return rec


run = f"{args.model}-{args.tag}-c{args.concurrency}-{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%SZ}"
out = pathlib.Path(args.out)
out.mkdir(parents=True, exist_ok=True)
started = datetime.datetime.now(datetime.timezone.utc).isoformat()
t0 = time.perf_counter()
done = 0
with (out / f"{run}.jsonl").open("w", encoding="utf-8", newline="\n") as f, cf.ThreadPoolExecutor(args.concurrency) as pool:
    for rec in pool.map(call, rows):
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        done += 1
        if done % 200 == 0:
            print(f"  {done}/{len(rows)}", flush=True)
wall = time.perf_counter() - t0


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


meta = {"run": run, "model": args.model, "tag": args.tag, "concurrency": args.concurrency, "rows": len(rows),
        "max_tokens": args.max_tokens, "started_utc": started, "wall_clock_s": round(wall, 2),
        "gateway": url, "host": platform.node(),
        "gpu": sh(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"]),
        "adapter_version": (os.path.basename(os.readlink("/opt/w2/adapters/current"))
                            if os.path.islink("/opt/w2/adapters/current") else None)}
(out / f"{run}.meta.json").write_text(json.dumps(meta, indent=2) + "\n")
ok = sum(1 for l in (out / f"{run}.jsonl").read_text(encoding="utf-8").splitlines() if '"status": 200' in l)
print(json.dumps({"run": run, "rows": len(rows), "ok": ok, "wall_clock_s": meta["wall_clock_s"]}))
