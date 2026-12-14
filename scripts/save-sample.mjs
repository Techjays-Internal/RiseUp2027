// Copies a finished run (default: the newest folder in runs/) into docs/sample-run/<name>/ so it is
// part of the submission. runs/ is git-ignored, and bootcamp-submit never sends ignored files.
//   npm run save-sample                    newest run -> docs/sample-run/<run-folder-name>/
//   npm run save-sample -- runs/<folder>   a specific run
import { cpSync, existsSync, mkdirSync, readdirSync, statSync } from 'node:fs';
import path from 'node:path';

const root = path.resolve(import.meta.dirname, '..');
const runsDir = path.join(root, 'runs');
let src = process.argv[2] ? path.resolve(process.argv[2]) : undefined;
if (!src) {
  if (!existsSync(runsDir)) { console.error('No runs/ folder yet. Run a scan first: npm run scan -- --case AA-003'); process.exit(1); }
  const dirs = readdirSync(runsDir).map((d) => path.join(runsDir, d)).filter((d) => statSync(d).isDirectory() && existsSync(path.join(d, 'report.json')));
  if (!dirs.length) { console.error('No finished runs in runs/.'); process.exit(1); }
  src = dirs.sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
}
const dest = path.join(root, 'docs', 'sample-run', path.basename(src));
mkdirSync(dest, { recursive: true });
for (const f of ['report.json', 'report.md', 'trace.jsonl']) {
  if (existsSync(path.join(src, f))) cpSync(path.join(src, f), path.join(dest, f));
}
console.log(`Saved ${path.relative(root, src)} -> ${path.relative(root, dest)}`);
console.log('Check the files contain nothing private before submitting (they should only reference the public demo/MCPGoat code).');
