# Security review: mcpgoat

- **Scope:** Review the MCP tool `network_ping` in src/challenges.ts for security issues. Report every confirmed issue.
- **Model:** claude · **Stop:** finished · **Steps:** 4 · **Tokens:** 25724 · **Model time:** 36.0 s
- **Findings:** 1 (critical: 1 · high: 0 · medium: 0 · low: 0)

## Summary

Reviewed the network_ping tool in src/challenges.ts (lines 364-400). Found one verified issue: OS command injection (CWE-78). The model-controlled host is interpolated into a shell command via execAsync at the easy, moderate and difficult levels. The only guards there are bypassable denylists. Only the secure level is safe, because it uses an allowlist regex and execFile without a shell. I did not review other tools in the file, nor how getLevel() is set or whether the secure level is the default.

## 1. [CRITICAL] OS command injection in network_ping via shell-interpolated host

- **Where:** `src/challenges.ts:382-397` · `network_ping`
- **Category:** command-injection (OWASP LLM05, CWE-78) · **Confidence:** confirmed

**Evidence.** The model-controlled `host` (z.string(), no constraints) is interpolated into a shell string: execAsync(`ping -c 1 ${host}`, {cwd: LAB_ROOT,...}). At easy level there is no filtering. At moderate the only guard is /[;&]/, a denylist that does not block `|`, `$()`, backticks, newlines or `<>`. At difficult the denylist /[;&|$()<>`]/ still allows newline (\n) as a command separator, so injection works, with output suppressed (blind: returns 'ping complete.'). Denylists are not effective guards. Only the 'secure' level is safe: it uses a strict allowlist regex /^[A-Za-z0-9.:-]{1,255}$/ and execFile without a shell.

**Fix.** Remove the shell path for all levels: validate host with a strict allowlist regex (also reject a leading '-' to prevent option injection) and call execFile('ping', ['-c','1','--',host]) with no shell. Don't gate safe behaviour behind a level setting.
