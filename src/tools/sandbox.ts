// Keeps every file operation inside the target directory and away from secrets.
// This is a hard guard in code, not a prompt instruction: the model can ask for anything,
// the sandbox decides what it gets.
import { realpathSync, statSync } from 'node:fs';
import path from 'node:path';

export class SandboxError extends Error {}

// Never read these, even inside the target. Patterns match a relative path with forward slashes.
const DENY: RegExp[] = [
  /(^|\/)\.env(\.|$)/i, // .env, .env.local ... (.env.example is allowed below)
  /(^|\/)\.git(\/|$)/,
  /(^|\/)node_modules(\/|$)/,
  /(^|\/)id_(rsa|dsa|ecdsa|ed25519)(\.pub)?$/i,
  /\.(pem|key|p12|pfx|jks|keystore|kdbx)$/i,
  /(^|\/)\.(npmrc|pypirc|netrc|docker\/config\.json)$/i,
  /(^|\/)(credentials|secrets?)(\.[a-z]+)?$/i,
];
const ALLOW_OVERRIDE: RegExp[] = [/(^|\/)\.env\.(example|sample|template)$/i];

export function isDenied(rel: string): boolean {
  const p = rel.replaceAll('\\', '/');
  if (ALLOW_OVERRIDE.some((re) => re.test(p))) return false;
  return DENY.some((re) => re.test(p));
}

export class Sandbox {
  readonly root: string;
  /** Extra relative paths the agent may not open (e.g. answer keys in a benchmark target). */
  private readonly hidden: string[];

  constructor(root: string, hidden: string[] = []) {
    const abs = path.resolve(root);
    if (!statSync(abs, { throwIfNoEntry: false })?.isDirectory()) throw new SandboxError(`target is not a directory: ${root}`);
    this.root = realpathSync(abs);
    this.hidden = hidden.map((h) => h.replaceAll('\\', '/').replace(/\/+$/, ''));
  }

  /** Relative display path (forward slashes) for an absolute path inside the root. */
  rel(abs: string): string {
    return path.relative(this.root, abs).split(path.sep).join('/') || '.';
  }

  /**
   * Resolves a model-supplied path. Rejects absolute paths, escapes (.. or symlinks), denied and hidden files.
   * Returns the real absolute path.
   */
  resolve(input: string): string {
    if (typeof input !== 'string' || input.length === 0 || input.length > 500) throw new SandboxError('path must be a non-empty string');
    if (input.includes('\0')) throw new SandboxError('invalid path');
    const cleaned = input.replaceAll('\\', '/');
    if (path.isAbsolute(cleaned) || /^[a-zA-Z]:/.test(cleaned)) throw new SandboxError('absolute paths are not allowed; use a path relative to the target root');
    const abs = path.resolve(this.root, cleaned);
    if (abs !== this.root && !abs.startsWith(this.root + path.sep)) throw new SandboxError('path escapes the target root');
    // Check the requested path before touching the disk, so a blocked file is reported as blocked
    // (not "not found") and the agent learns nothing about whether it exists.
    const lexical = this.rel(abs);
    if (isDenied(lexical)) throw new SandboxError(`access to ${lexical} is blocked (secrets/VCS/dependencies)`);
    if (this.isHidden(lexical)) throw new SandboxError(`access to ${lexical} is blocked for this scan`);
    let real: string;
    try {
      real = realpathSync(abs);
    } catch {
      throw new SandboxError(`not found: ${cleaned}`);
    }
    if (real !== this.root && !real.startsWith(this.root + path.sep)) throw new SandboxError('path escapes the target root (symlink)');
    const rel = this.rel(real);
    if (isDenied(rel)) throw new SandboxError(`access to ${rel} is blocked (secrets/VCS/dependencies)`);
    if (this.isHidden(rel)) throw new SandboxError(`access to ${rel} is blocked for this scan`);
    return real;
  }

  isHidden(rel: string): boolean {
    return this.hidden.some((h) => rel === h || rel.startsWith(h + '/'));
  }
}
