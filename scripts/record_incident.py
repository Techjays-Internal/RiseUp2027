"""Turns a Cloud Logging JSON export into an anonymised fixture log.

    gcloud logging read '<filter>' --format=json > raw.json
    python scripts/record_incident.py raw.json [raw2.json ...] \
        --out fixtures/incidents/<id>/logs.jsonl \
        --name "First Last" --name "Other Person" \
        --domain example-company.com

Each output line is one entry:
    {"timestamp", "severity", "revision", "kind": "app", "message"}
    {"timestamp", "severity", "revision", "kind": "request", "method", "url", "status", "latency_ms"}

Anonymising (see fixtures/incidents/README.md):
- every email address -> user_<n>@example.com (the same address keeps the same number)
- each --name (and its underscore/upper-case forms) -> "Person <A, B, ...>"
- 64-character hex tokens (interview links) -> <token-n>
- uploaded file names under resumes/ -> resumes/resume_<n>.pdf
- each --domain, and the company word before it -> example.com / example
- IPv4 addresses -> 10.0.<n>.<n>
- WebRTC ICE credentials (ice-ufrag / ice-pwd) -> <redacted>
- app messages longer than --max-chars are cut (long payloads such as full
  interview plans are company content, and the agent does not need them)
- trace/span IDs are dropped

The script then scans the output for anything that still looks personal and
exits non-zero if it finds some. Review the output by hand before committing.
"""
import argparse
import json
import re
import sys
from pathlib import Path

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
TOKEN = re.compile(r'\b[0-9a-f]{64}\b')
IPV4 = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
RESUME = re.compile(r'resumes/[^\s\'")]+')
ICE = re.compile(r'(a=ice-(?:ufrag|pwd):)[^\\\s\'"]+')
SECRET_HINTS = re.compile(r'AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]{20,}')


class Anonymiser:
    def __init__(self, names, domains):
        self.maps = {'email': {}, 'token': {}, 'ip': {}, 'resume': {}}
        self.name_patterns = []
        for index, name in enumerate(names):
            label = f'Person {chr(ord("A") + index)}'
            variants = {name, name.upper(), name.replace(' ', '_'), name.upper().replace(' ', '_')}
            parts = [p for p in name.split() if len(p) >= 4]
            variants.update(parts)
            variants.update(p.upper() for p in parts)
            for variant in sorted(variants, key=len, reverse=True):
                self.name_patterns.append((re.compile(re.escape(variant), re.I), label))
        self.domains = []
        for domain in domains:
            company = domain.split('.')[0]
            self.domains.append((re.compile(r'[\w.-]*' + re.escape(domain), re.I), 'example.com'))
            self.domains.append((re.compile(re.escape(company), re.I), 'example'))

    def _numbered(self, kind, value, template):
        table = self.maps[kind]
        if value not in table:
            table[value] = template.format(n=len(table) + 1)
        return table[value]

    def text(self, value):
        if not value:
            return value
        value = EMAIL.sub(lambda m: self._numbered('email', m.group(0).lower(), 'user_{n}@example.com'), value)
        value = TOKEN.sub(lambda m: self._numbered('token', m.group(0), '<token-{n}>'), value)
        value = RESUME.sub(lambda m: self._numbered('resume', m.group(0), 'resumes/resume_{n}.pdf'), value)
        value = IPV4.sub(lambda m: self._numbered('ip', m.group(0), '10.0.{n}.{n}'), value)
        value = ICE.sub(r'\1<redacted>', value)
        for pattern, label in self.name_patterns:
            value = pattern.sub(label, value)
        for pattern, replacement in self.domains:
            value = pattern.sub(replacement, value)
        return value


def convert(entry, anon, max_chars):
    base = {
        'timestamp': entry.get('timestamp'),
        'severity': entry.get('severity', 'DEFAULT'),
        'revision': entry.get('resource', {}).get('labels', {}).get('revision_name'),
    }
    request = entry.get('httpRequest')
    if request:
        latency = request.get('latency', '')
        try:
            latency_ms = round(float(latency.rstrip('s')) * 1000)
        except ValueError:
            latency_ms = None
        return {**base, 'kind': 'request', 'method': request.get('requestMethod'),
                'url': anon.text(request.get('requestUrl')), 'status': request.get('status'),
                'latency_ms': latency_ms}
    message = entry.get('textPayload')
    if message is None:
        message = json.dumps(entry.get('jsonPayload', {}))
    message = anon.text(message.rstrip('\n'))
    if len(message) > max_chars:
        message = message[:max_chars] + f' …[cut {len(message) - max_chars} chars]'
    return {**base, 'kind': 'app', 'message': message}


def leaks(lines, names, domains):
    problems = []
    for number, line in enumerate(lines, 1):
        for email in EMAIL.findall(line):
            if not email.endswith('@example.com'):
                problems.append(f'line {number}: email {email}')
        if SECRET_HINTS.search(line):
            problems.append(f'line {number}: looks like a secret')
        lowered = line.lower()
        for word in [w for n in names for w in n.split() if len(w) >= 4] + [d.split('.')[0] for d in domains]:
            if word.lower() in lowered:
                problems.append(f'line {number}: contains "{word}"')
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('inputs', nargs='+', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--name', action='append', default=[], help='person name to replace (repeatable)')
    parser.add_argument('--domain', action='append', default=[], help='company domain to replace (repeatable)')
    parser.add_argument('--max-chars', type=int, default=500, help='cut app messages longer than this')
    args = parser.parse_args(argv)

    anon = Anonymiser(args.name, args.domain)
    entries = []
    for path in args.inputs:
        entries.extend(json.loads(path.read_text()))
    entries.sort(key=lambda e: e.get('timestamp', ''))
    lines = [json.dumps(convert(e, anon, args.max_chars), ensure_ascii=False) for e in entries]

    problems = leaks(lines, args.name, args.domain)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text('\n'.join(lines) + '\n')
    print(f'Wrote {len(lines)} entries to {args.out}')
    print('Replaced: ' + ', '.join(f'{len(v)} {k}s' for k, v in anon.maps.items()))
    if problems:
        print(f'{len(problems)} possible leaks:')
        print('\n'.join(problems[:30]))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
