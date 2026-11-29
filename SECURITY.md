# Security

The Windows companion runs in the signed-in user's session. Bind it to loopback and keep the data directory accessible only to that user. The launcher ticket grants local owner access. Treat it as a credential and avoid sharing a browser window or output containing it. Do not expose the companion through a LAN bind, public reverse proxy, or port forward.

## Controls

- The API checks the exact host and mutation origin. WebSocket access checks the owner cookie and origin.
- The executor runs a fixed typed tool registry. All write-capable plans require human approval of the exact plan. Trusted replay is restricted to saved read-only workflows.
- Inbox actions stay within the managed workspace and skip links or reparse points. Undo compares the recorded file hash and leaves conflicts in place.
- Repository checkout uses GitHub HTTPS, an isolated Git configuration, disabled redirects, and no submodule checkout. Repository contents never become instructions for the executor.
- Browser form actions use a fresh context with a single local GET destination. Each value is read back for verification.
- Vendor endpoints are fixed and loopback endpoints are validated. Cloud plan generation is opt-in. Windows DPAPI protects stored provider keys under the current Windows account.
- Imported documents are read locally with size and extraction bounds. Common credential patterns are redacted in plan prompts and textual evidence. Keep secrets out of ordinary prompts, notes, and documents.

## Scope

This is a single-user companion. It does not sandbox arbitrary programs, protect against malware already running as the same Windows user, implement multi-tenant privileges, or handle external payment or messaging. Local task history can contain personal paths, file names, or operation details. Keep runtime data out of version control.

Report a suspected vulnerability privately to the maintainer before posting a public write-up. Include the affected version, environment, and a description of the impact. Remove secrets, tokens, and personal data from reports.
