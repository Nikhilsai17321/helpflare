# HelpFlare security notes

## Implemented controls

- User passwords are stored as Werkzeug password hashes; minimum length is 12 characters.
- User and admin sessions use CSRF-protected state-changing routes. User auth and admin access are separate.
- User registration/sign-in and admin login use per-process IP-based attempt limits.
- Cookie security settings can be enabled for HTTPS deployment. Trust forwarded headers only behind the configured proxy.
- Catalogue input is validated; published entries require an HTTPS source and verification date.
- Recommendation text is processed per request and is not persisted.
- Pilot evaluation validates CSV shape, consent/de-identification attestations, labels, reviewer codes, and common direct identifiers; it does not write evaluation rows to the production database.

## Known limits and deployment requirements

- No email verification or password reset. Account recovery requires an administrator/operator procedure that is not implemented.
- Authentication limits are process-local and reset on restart; do not rely on them as distributed rate limiting.
- Admin uses a shared configured password. Use a unique secret and protect the environment where it is set.
- Only obvious email, Indian phone, Aadhaar, and PAN formats are detected in pilot free text. This does not guarantee de-identification; human review and omission of uncertain text are required.
- Pilot approval/NCS state is stored in editable JSON. The gate detects accidental mismatch but is not a cryptographic signature or access control.
- Current project and freeze file Windows ACLs have numerous inherited Modify grants. Restricted reviewer storage has not been verified; do not put participant data in this project directory.
- Production log destinations, MySQL backup/restore, HTTPS endpoint, and real browser end-to-end behavior have not been verified in this environment.
- HTTPS termination is required for deployment. With `HELPFLARE_BEHIND_PROXY=true`, trust exactly one controlled proxy and keep Waitress bound to loopback.
- User and admin login lockouts are per-process, and the SSE endpoint consumes a worker thread per open connection; scale-out requires operational redesign.

## Secret handling

Never commit `.env`, database files, credentials, review CSVs, signing files, or private keys. If a credential was exposed in terminal output or chat, treat it as compromised and rotate it. This project does not use Android signing credentials for the debug build.

## Pilot boundary

Do not recruit participants or collect real evaluation data until access controls, log destinations, retention/deletion, withdrawal process, reviewer independence, consent wording, NCS human review, and supervisor/department approval are completed and recorded. See [pilot operations](PILOT_OPERATIONS.md).
