# Change log

## 15 November 2026 — pre-pilot readiness work

- Added narrow checks that reject common direct email, Indian phone, Aadhaar, and PAN patterns in pilot free-text fields; error output does not echo the text.
- Added a synthetic SQLite online-backup/restore unit test.
- Verified the offline Android debug APK build after correcting the session SDK path; emulator/device execution remains pending because ADB could not start.
- Refreshed the evaluator source checksum in the pilot freeze metadata.
- Updated the technical readiness record to distinguish automated checks from pending human, operational, and deployment checks.
- Added architecture, schema, security, test, deployment, pilot operations, and pre-pilot audit documentation.
- Kept pilot approval and NCS independent review pending; no live recommendation behavior changed.

## Earlier project milestones

See local Git history for the user authentication, NCS catalogue/matcher, pilot gate, and review workflow changes.
