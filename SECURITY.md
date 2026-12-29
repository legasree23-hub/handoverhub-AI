# Security and privacy

HandoverHub is an educational prototype, not an audited enterprise service. Use fictional employees, tasks and files only in any public demonstration.

- Manager creation is a local operator action; no default account is shipped. Employee self-registration requires manager approval.
- Passwords are hashed; do not share credentials or copy a local database to the repository.
- Keep signing keys, databases, environment files and private uploads outside Git and outside any public static directory. Check commit history as well as the current file list before making a repository public.
- Public deployment requires HTTPS, secure cookies, persistent private storage, backups, proxy-aware rate limits, and a production server. Attachment extensions are restricted, but uploaded files are not malware-scanned. Public registration has no corporate identity verification. There is no email-based recovery or account removal workflow.
- AI outputs are suggestions. No real-world accuracy or fairness evaluation has been conducted.

If you find a vulnerability, notify the repository maintainer privately, without posting credentials or sensitive records in a public issue.
