// Clones each scan target at its pinned commit into targets/.
// Safe to re-run: an existing target at the right commit is left alone.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

const root = path.resolve(import.meta.dirname, '..');
const { target } = JSON.parse(readFileSync(path.join(root, 'evals', 'golden', 'cases.json'), 'utf8'));
const dest = path.join(root, target.path);

const git = (args, cwd) => execFileSync('git', args, { cwd, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();

try {
  git(['--version']);
} catch {
  console.error('git is not installed or not on PATH.');
  process.exit(1);
}

if (existsSync(path.join(dest, '.git'))) {
  const head = git(['rev-parse', 'HEAD'], dest);
  if (head === target.commit) {
    console.log(`${target.name}: already at ${target.commit.slice(0, 7)} in ${target.path}`);
    process.exit(0);
  }
  console.log(`${target.name}: at ${head.slice(0, 7)}, moving to pinned ${target.commit.slice(0, 7)}`);
} else {
  mkdirSync(dest, { recursive: true });
  git(['init', '-q'], dest);
  git(['remote', 'add', 'origin', target.repo], dest);
}

console.log(`${target.name}: fetching ${target.repo} @ ${target.commit.slice(0, 7)} ...`);
git(['fetch', '-q', '--depth', '1', 'origin', target.commit], dest);
git(['-c', 'advice.detachedHead=false', 'checkout', '-q', 'FETCH_HEAD'], dest);
console.log(`${target.name}: ready in ${target.path}`);
console.log('Do NOT run npm install or start the target. AgentAudit only reads its source.');
