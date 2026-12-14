#!/usr/bin/env python3
"""Scanner benchmark: Checkov (built-in, and with infra-pilot custom checks) vs Trivy vs KICS,
plus gitleaks and Conftest, and the combined infra-pilot control stack.

Targets:
  insecure/  15 planted, labelled misconfigurations (bad01..bad15) -> detection rate
  secure/    hardened twin of insecure/                           -> noise (findings on fixed config)
  TerraGoat  terraform/aws of bridgecrewio/terragoat               -> volume and runtime

A planted issue counts as detected when a finding is reported on that resource (or, for
line-based tools such as secret scanners, on a line inside that resource's labelled block)
and the rule matches the issue's keyword pattern.

Conftest evaluates Terraform plans, so it needs the local AWS emulator (AWS_ENDPOINT_URL,
default http://localhost:4566). Without it, the Conftest column is reported as n/a.

Usage: python3 -I run.py <path-to-terragoat>
Writes results.json and prints a summary table.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time, pathlib, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TERRAGOAT = pathlib.Path(sys.argv[1]).resolve() / "terraform" / "aws"
KICS_QUERIES = "/opt/homebrew/opt/kics/share/kics/assets/queries"
CUSTOM_CHECKS = str(ROOT / "policies" / "checkov")
POLICIES = str(ROOT / "policies" / "terraform")
ENDPOINT = os.environ.get("AWS_ENDPOINT_URL", "http://localhost:4566")

PLANTED = {
    "01": ("S3 ACL public read", r"public|acl|read"),
    "02": ("S3 public access block disabled", r"public"),
    "03": ("SSH open to 0.0.0.0/0", r"ssh|22|0\.0\.0\.0|ingress|unrestricted|public|world|anywhere"),
    "04": ("All ports open to 0.0.0.0/0", r"0\.0\.0\.0|ingress|unrestricted|public|all port|world|anywhere"),
    "05": ("IAM wildcard admin policy", r"\*|wildcard|admin|full|privilege"),
    "06": ("RDS publicly accessible", r"public"),
    "07": ("RDS storage unencrypted", r"encrypt"),
    "08": ("RDS backups disabled", r"backup|retention"),
    "09": ("EC2 IMDSv1 allowed", r"imds|metadata|token"),
    "10": ("EC2 root volume unencrypted", r"encrypt"),
    "11": ("ECR scan on push disabled", r"scan"),
    "12": ("Hard-coded AWS secret key", r"secret|credential|key|password|hardcoded|hard-coded|sensitive"),
    "13": ("Lambda env var holds secret", r"secret|credential|environment|sensitive|hardcoded|hard-coded|key"),
    "14": ("ECS privileged container", r"privileged"),
    "15": ("ElastiCache no in-transit encryption", r"transit|encrypt|tls"),
}


def run(cmd, env=None, cwd=None):
    t = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd)
    return p, time.time() - t


def block_of(path):
    """Map line number -> planted id, from the '# badNN' headers in main.tf."""
    owner, cur = {}, None
    for i, line in enumerate(pathlib.Path(path).read_text().splitlines(), 1):
        m = re.match(r"#\s*(?:bad|good)(\d\d)\b", line.strip())
        if m:
            cur = m.group(1)
        elif line.startswith("resource ") or line.startswith("locals") or line.startswith("provider"):
            pass
        owner[i] = cur
    return owner


def tag_lines(findings, target):
    """For line-based findings, add the owning badNN block to the resource field."""
    f = pathlib.Path(target) / "main.tf"
    if not f.exists():
        return findings
    owner = block_of(f)
    for x in findings:
        if x.get("line") and owner.get(x["line"]):
            x["res"] = f'{x.get("res","")} bad{owner[x["line"]]}'
    return findings


# ---------------------------------------------------------------- scanners

def _checkov(target, extra):
    p, dt = run(["checkov", "-d", str(target), "-o", "json", "--quiet", "--compact"] + extra)
    data = json.loads(p.stdout or "{}")
    docs = data if isinstance(data, list) else [data]
    out = []
    for d in docs:
        for c in d.get("results", {}).get("failed_checks", []):
            line = (c.get("file_line_range") or [None])[0]
            out.append({"id": c["check_id"], "title": c.get("check_name", ""), "res": c.get("resource") or "", "line": line})
    return tag_lines(out, target), dt


def checkov(target):
    return _checkov(target, ["--framework", "terraform"])


def checkov_custom(target):
    return _checkov(target, ["--framework", "terraform", "secrets", "--external-checks-dir", CUSTOM_CHECKS])


def trivy(target):
    p, dt = run(["trivy", "config", "--quiet", "--format", "json", str(target)])
    data = json.loads(p.stdout or "{}")
    out = []
    for r in data.get("Results") or []:
        for m in r.get("Misconfigurations") or []:
            if m.get("Status") != "FAIL":
                continue
            cm = m.get("CauseMetadata") or {}
            out.append({"id": m.get("ID", ""), "title": m.get("Title", "") + " " + m.get("Message", ""), "res": cm.get("Resource", ""),
                        "line": cm.get("StartLine")})
    return tag_lines(out, target), dt


def kics(target):
    # Secrets queries are ON (the earlier run passed `--disable-secrets false`, which KICS reads as "disable").
    with tempfile.TemporaryDirectory() as d:
        p, dt = run(["kics", "scan", "-p", str(target), "-o", d, "--report-formats", "json",
                     "--queries-path", KICS_QUERIES, "--silent", "--no-progress"])
        f = pathlib.Path(d) / "results.json"
        data = json.loads(f.read_text()) if f.exists() else {}
    out = []
    for q in data.get("queries", []):
        for fl in q.get("files", []):
            out.append({"id": q.get("query_id", "")[:8], "title": q.get("query_name", "") + " " + fl.get("issue_type", ""),
                        "res": f'{fl.get("resource_type","")}.{fl.get("resource_name","")} {fl.get("search_key","")}', "line": fl.get("line")})
    return tag_lines(out, target), dt


def gitleaks(target):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        rep = tf.name
    try:
        p, dt = run(["gitleaks", "dir", str(target), "--no-banner", "--exit-code", "0", "-f", "json", "-r", rep])
        data = json.loads(pathlib.Path(rep).read_text() or "[]")
    finally:
        os.unlink(rep)
    out = [{"id": l["RuleID"], "title": "secret " + l["RuleID"], "res": "", "line": l["StartLine"]} for l in data]
    return tag_lines(out, target), dt


def emulator_up():
    try:
        urllib.request.urlopen(ENDPOINT + "/_floci/health", timeout=3)
        return True
    except Exception:
        return False


def plan_json(target):
    """Plan the fixture against the local emulator and return the plan JSON path (in a temp dir)."""
    work = tempfile.mkdtemp(prefix="bench-plan-")
    shutil.copy(pathlib.Path(target) / "main.tf", work)
    pathlib.Path(work, "app.zip").write_text("x")
    pathlib.Path(work, "override.tf").write_text(
        'provider "aws" {\n  access_key = "test"\n  secret_key = "test"\n  skip_credentials_validation = true\n'
        '  skip_requesting_account_id = true\n  skip_metadata_api_check = true\n}\n')
    env = dict(os.environ, AWS_ENDPOINT_URL=ENDPOINT)
    for cmd in (["terraform", "init", "-input=false", "-no-color"], ["terraform", "plan", "-input=false", "-no-color", "-out=p.bin"]):
        p, _ = run(cmd, env=env, cwd=work)
        if p.returncode != 0:
            raise RuntimeError(p.stderr[-500:])
    p, _ = run(["terraform", "show", "-json", "p.bin"], cwd=work)
    out = pathlib.Path(work, "plan.json")
    out.write_text(p.stdout)
    return work, out


def conftest(target):
    work, pj = plan_json(target)
    try:
        p, dt = run(["conftest", "test", "--policy", POLICIES, "--namespace", "infrapilot", "--no-color", "-o", "json", str(pj)])
        data = json.loads(p.stdout or "[]")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out = []
    for r in data:
        for f in r.get("failures") or []:
            msg = f["msg"]
            m = re.search(r"(bad\d\d|good\d\d)", msg)
            out.append({"id": msg.split(" ")[0], "title": msg, "res": m.group(1) if m else "", "line": None})
    # IP-004 (root-module resources) fires on every fixture resource by design; it is not a planted-issue detector.
    return [o for o in out if o["id"] != "IP-004"], dt


SCANNERS = {"checkov": checkov, "checkov+custom": checkov_custom, "trivy": trivy, "kics": kics, "gitleaks": gitleaks, "conftest": conftest}
STACK = ["checkov+custom", "trivy", "gitleaks", "conftest"]  # the infra-pilot control stack


def detected(findings):
    hits = {}
    for nn, (_, kw) in PLANTED.items():
        rx = re.compile(kw, re.I)
        hits[nn] = any(f"bad{nn}" in f["res"] and rx.search(f["id"] + " " + f["title"]) for f in findings)
    return hits


def main():
    results = {}
    plan_ok = emulator_up()
    for name, fn in SCANNERS.items():
        if name == "conftest" and not plan_ok:
            results[name] = None
            continue
        ins, t_ins = fn(HERE / "insecure")
        sec, t_sec = fn(HERE / "secure")
        tg, t_tg = (fn(TERRAGOAT) if name not in ("conftest",) else ([], 0.0))
        hits = detected(ins)
        results[name] = {
            "recall": sum(hits.values()), "hits": hits,
            "insecure_findings": len(ins), "secure_findings_noise": len(sec),
            "terragoat_findings": len(tg) if name != "conftest" else None,
            "runtime_s": {"insecure": round(t_ins, 1), "secure": round(t_sec, 1), "terragoat": round(t_tg, 1)},
            "secure_noise_rules": sorted({f["id"] + " " + f["title"][:70] for f in sec}),
        }
    stack_hits = {nn: any(results[s] and results[s]["hits"][nn] for s in STACK) for nn in PLANTED}
    results["combined_stack"] = {"members": STACK, "hits": stack_hits, "recall": sum(stack_hits.values()),
                                 "secure_findings_noise": sum((results[s] or {}).get("secure_findings_noise", 0) for s in STACK)}
    (HERE / "results.json").write_text(json.dumps(results, indent=2))

    names = list(SCANNERS) + ["STACK"]
    col = lambda n: results["combined_stack"] if n == "STACK" else results[n]
    w = 15
    print(f"{'Planted issue':40}" + "".join(f"{n:>{w}}" for n in names))
    for nn, (desc, _) in PLANTED.items():
        print(f"{'bad'+nn+' '+desc:40}" + "".join(f"{('n/a' if col(n) is None else 'yes' if col(n)['hits'][nn] else '-'):>{w}}" for n in names))
    print("-" * (40 + w * len(names)))
    for label, key in [("Detected (of 15)", "recall"), ("Noise on secure/ (lower = better)", "secure_findings_noise"),
                       ("Findings on TerraGoat AWS", "terragoat_findings")]:
        print(f"{label:40}" + "".join(f"{('n/a' if col(n) is None else str(col(n).get(key)) if col(n).get(key) is not None else '-'):>{w}}" for n in names))


if __name__ == "__main__":
    main()
