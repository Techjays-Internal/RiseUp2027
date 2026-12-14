"""Gemini generateContent client with a record/replay cassette.

record  calls the API (needs GEMINI_API_KEY) and appends each exchange to a cassette file.
replay  returns the recorded responses in order and checks each request is byte-for-byte the one that
        was recorded (by hash), so a fresh clone reproduces every committed run with no key and no
        network. A changed prompt, tool spec or evidence makes replay fail loudly instead of drifting.
"""
import hashlib, json, os, pathlib, time, urllib.error, urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _key():
    k = os.environ.get("GEMINI_API_KEY")
    if not k:
        env = pathlib.Path(__file__).resolve().parents[1] / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("GEMINI_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip('"')
    if not k:
        raise RuntimeError("GEMINI_API_KEY not set (only needed for --mode record)")
    return k


class Cassette:
    def __init__(self, path, mode):
        self.path, self.mode, self.i = pathlib.Path(path), mode, 0
        if mode == "replay":
            if not self.path.exists():
                raise FileNotFoundError(f"no recording at {self.path}; run with --mode record first")
            self.items = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        elif mode == "record":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text("", encoding="utf-8")
        else:
            raise ValueError(mode)

    def call(self, model, body, timeout=120):
        h = hashlib.sha256(json.dumps({"model": model, "body": body}, sort_keys=True).encode()).hexdigest()
        if self.mode == "replay":
            if self.i >= len(self.items):
                raise RuntimeError("replay ran past the end of the recording")
            item = self.items[self.i]; self.i += 1
            if item["request_sha256"] != h:
                raise RuntimeError(f"replay mismatch at call {self.i}: the request differs from the recording "
                                   "(prompt, tools or evidence changed); re-record")
            return item["response"], item["latency_s"]
        t = time.perf_counter()
        req = urllib.request.Request(API.format(model=model), data=json.dumps(body).encode(),
                                     headers={"x-goog-api-key": _key(), "content-type": "application/json"})
        for attempt in range(3):                 # transient 429/5xx only; anything else is a real error
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    resp = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 503) and attempt < 2:
                    time.sleep(5 * (attempt + 1)); continue
                raise RuntimeError(f"Gemini HTTP {e.code}: {e.read()[:300].decode(errors='replace')}")
        lat = round(time.perf_counter() - t, 3)
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"request_sha256": h, "latency_s": lat, "response": resp}) + "\n")
        return resp, lat
