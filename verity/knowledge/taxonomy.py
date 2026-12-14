"""Fixed list of weaknesses the agent may report.

A closed list keeps findings comparable across runs and lets evals grade with plain code.
`csf` is the NIST CSF 2.0 category the weakness falls under.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Weakness:
    title: str
    severity: str  # low | medium | high | critical
    csf: str
    fix: str


WEAKNESSES: dict[str, Weakness] = {
    "no_spf": Weakness("No SPF record", "medium", "PR.PS", "Publish an SPF TXT record listing your mail senders."),
    "no_dmarc": Weakness("No DMARC record", "medium", "PR.PS", "Publish a DMARC record, start at p=none with reporting, move to p=quarantine."),
    "weak_dmarc": Weakness("DMARC not enforced (p=none)", "low", "PR.PS", "Move DMARC policy to p=quarantine or p=reject once reports are clean."),
    "no_https": Weakness("Website not served over HTTPS", "high", "PR.DS", "Serve the site over HTTPS with a valid certificate."),
    "tls_expired": Weakness("TLS certificate expired or expiring within 14 days", "high", "PR.DS", "Renew the certificate and automate renewal."),
    "tls_outdated_protocol": Weakness("Outdated TLS protocol (below TLS 1.2)", "medium", "PR.DS", "Disable TLS 1.0/1.1; require TLS 1.2+."),
    "missing_hsts": Weakness("Missing HSTS header", "low", "PR.PS", "Send Strict-Transport-Security with max-age >= 31536000."),
    "missing_csp": Weakness("Missing Content-Security-Policy header", "low", "PR.PS", "Add a Content-Security-Policy that restricts script sources."),
    "missing_security_headers": Weakness("Missing basic security headers (X-Content-Type-Options, X-Frame-Options or Referrer-Policy)", "low", "PR.PS", "Send X-Content-Type-Options: nosniff, X-Frame-Options: SAMEORIGIN and Referrer-Policy: strict-origin-when-cross-origin."),
    "server_version_disclosed": Weakness("Web server reveals its software version", "low", "PR.PS", "Remove version numbers from the Server and X-Powered-By headers."),
    "no_mfa": Weakness("MFA not required for staff accounts", "high", "PR.AA", "Require MFA on email, admin and remote-access accounts."),
    "shared_admin_accounts": Weakness("Shared administrator accounts", "high", "PR.AA", "Give each admin a named account; remove shared logins."),
    "no_backup_testing": Weakness("Backups are not restore-tested", "high", "RC.RP", "Test a restore at least quarterly and record the result."),
    "no_incident_response_plan": Weakness("No incident response plan", "high", "RS.MA", "Write a one-page incident plan: who to call, first steps, contacts."),
    "no_security_training": Weakness("No security awareness training", "medium", "PR.AT", "Run phishing awareness training at onboarding and yearly."),
    "no_asset_inventory": Weakness("No inventory of devices and systems", "medium", "ID.AM", "Keep a list of devices, systems and owners; review quarterly."),
    "no_vendor_risk_process": Weakness("No security review of vendors and suppliers", "medium", "GV.SC", "Keep a vendor list; ask key vendors for their security posture yearly."),
    "past_breach_reported": Weakness("Publicly reported past breach or incident", "high", "ID.RA", "Confirm the root cause was fixed and document lessons learned."),
    "leaked_credentials_reported": Weakness("Staff login credentials reported leaked (e.g. found in a paste or combo list), separate from a breach of the company's own site", "critical", "PR.AA", "Reset affected passwords, enforce MFA, monitor for reuse."),
    "exposed_sensitive_files": Weakness("Secret files (.env/.git) downloadable from the website", "critical", "PR.DS", "Remove the files from the web root, rotate any secrets they contained."),
    "sql_injection_suspected": Weakness("Database error shown to an SQL injection probe", "high", "PR.PS", "Use parameterised queries, validate input, and hide database errors from visitors."),
    "reflected_xss": Weakness("Website reflects script input unescaped (XSS)", "medium", "PR.PS", "Encode output, validate input, and add a Content-Security-Policy."),
    "directory_traversal": Weakness("Server files readable through a path-traversal probe", "critical", "PR.DS", "Validate file paths against an allow-list and patch the web server or app."),
    "risky_ports_open": Weakness("Database, remote-desktop or plaintext-login port open to the internet", "high", "PR.IR", "Close the port at the firewall or allow only known IPs or a VPN."),
    "no_patch_process": Weakness("No defined patching process", "high", "PR.PS", "Patch critical updates within 14 days; track it."),
}

SEVERITIES = ("critical", "high", "medium", "low")

WHY = {  # one plain sentence per weakness: why it matters to the business (shown in the report)
    "no_spf": "Without SPF anyone can send email that looks like it comes from your domain, and receivers cannot tell.",
    "no_dmarc": "Without DMARC, receivers have no instruction on what to do with forged email using your domain, and you get no reports about it.",
    "weak_dmarc": "A DMARC policy of p=none only reports forged email; it does not stop it from reaching customers.",
    "no_https": "Visitors' logins and form data can be read or changed in transit, and browsers warn them off the site.",
    "tls_expired": "An expired certificate makes browsers block the site and breaks any service that depends on it.",
    "tls_outdated_protocol": "Old TLS versions have known weaknesses and fail common compliance checks.",
    "missing_hsts": "Without HSTS a visitor can be tricked into using the insecure version of the site.",
    "missing_csp": "Without a Content-Security-Policy, injected scripts run freely if any page has a flaw.",
    "missing_security_headers": "These headers block simple attacks such as clickjacking and content sniffing; they cost nothing to add.",
    "server_version_disclosed": "Publishing the exact software version tells attackers which known exploits to try.",
    "no_mfa": "A stolen or guessed password alone is enough to take over email and admin accounts, the most common way in.",
    "shared_admin_accounts": "A shared login cannot show who did what, and cannot be revoked for one person without disrupting everyone.",
    "no_backup_testing": "Untested backups often fail when they are needed most, which turns ransomware or a failure into a lost business.",
    "no_incident_response_plan": "Without a plan, the first hours of an incident are lost deciding who to call and what to do.",
    "no_security_training": "Most attacks start with a person clicking something; untrained staff are the usual weak point.",
    "no_asset_inventory": "You cannot protect, patch or retire systems you do not know you have.",
    "no_vendor_risk_process": "A supplier's breach becomes your breach, and you will not know your exposure without asking.",
    "past_breach_reported": "A public breach shows that attackers have been in before and that customers may already be affected.",
    "leaked_credentials_reported": "Leaked logins are used by attackers right away, often against other accounts that reuse the password.",
    "exposed_sensitive_files": "Anyone on the internet can download these files, and they usually contain passwords or keys.",
    "sql_injection_suspected": "An injectable page can let an attacker read or change the whole database.",
    "reflected_xss": "An attacker can run their script in a visitor's browser, for example to steal a login session.",
    "directory_traversal": "An attacker can read files from the server that were never meant to be public.",
    "risky_ports_open": "Databases, remote desktop and plaintext logins on the open internet are attacked within hours.",
    "no_patch_process": "Known flaws stay open for months, and most breaches use flaws that already had a fix.",
}
