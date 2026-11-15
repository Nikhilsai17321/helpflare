# HelpFlare pre-pilot readiness audit

**Review date:** 15 November 2026  
**Branch:** `codex/pre-pilot-readiness`  
**Purpose:** technical handover and readiness tracking; not pilot authorization.

**Project-owner decision:** Demo/submission readiness approved on 15 November 2026. The approval is limited to presenting the software project and does not authorize participant recruitment or data collection.

## Decision

The application is suitable for a classroom/demo review and for further controlled technical review. It is **not ready for participant recruitment or real pilot data collection**. The pilot gate correctly remains closed because independent NCS review and supervisor/department approval are pending. Access restrictions, deployment logs, real database recovery, and operational deletion/withdrawal are also unverified.

## Scope reviewed

- Flask routes, shared matcher, user/admin authentication, and API behavior.
- SQLite catalogue and schema access; MySQL configuration by code/docs.
- Browser and Android client source, plus existing automated tests.
- Offline evaluation input validation, freeze gate, output behavior, and documentation.
- Git state and tracked-file boundaries. Repository has no configured remote.

## Verified

- User register/sign-in/sign-out and authenticated recommendation API have automated coverage.
- Admin catalogue changes require authentication and CSRF checks.
- Recommendation descriptions are not written to the application database.
- Pilot evaluator is read-only, checks freeze/catalogue consistency, validates structured reviewer CSVs, and stops while approval/NCS fields are pending.
- Common direct identifier patterns in pilot free-text are rejected; tests confirm rejection messages do not echo the text.
- SQLite backup/restore API works in a synthetic temporary-database test only.
- Local database has four published catalogue entries and matches the freeze snapshot.
- `python -m py_compile app.py matching.py nlp_experiment.py manage_db.py wsgi.py` passed.
- `python -m unittest discover -s tests -v`: 37 tests passed.
- Android debug APK built successfully offline with Gradle 9.6 and the Android Studio JBR after pointing `ANDROID_HOME` and `ANDROID_SDK_ROOT` to the installed SDK. The APK was generated at `android/app/build/outputs/apk/debug/app-debug.apk`.
- Android emulator smoke test passed: APK installed/launched, disposable registration succeeded against a temporary local database, and the synthetic job/resume query returned NCS. The server/database were removed and emulator app data cleared afterward. The APK remains installed at the clean sign-in screen.
- No physical device or target browser was tested. Release signing and a deployed HTTPS API are not configured.

## Findings and required follow-up

| Priority | Finding | Required next action |
|---|---|---|
| Critical before pilot | Supervisor/department approval and participant authorization are pending. | Obtain and record genuine approvals; do not recruit before that. |
| Critical before pilot | NCS independent human checklist is blank/pending. | Have an independent reviewer complete the checklist in `PILOT_APPROVAL_DRAFT.md`. |
| High | Windows ACLs for project/freeze files include numerous inherited Modify grants. | Move future evaluation files to an institution-approved restricted location and verify its actual ACL/access list. Do not adjust inherited ACLs blindly. |
| High | Direct identifier patterns are a narrow screen and cannot establish de-identification. | Human review each case; omit uncertain content. Consider a qualified privacy review before any real data. |
| High | Production log destination/privacy behavior is not verified. | Inspect the selected WSGI/reverse-proxy/host logs and confirm descriptions, credentials, and request bodies are not logged. |
| High | MySQL backup/restore and operational recovery are not verified. | Test a documented MySQL backup and restore in a non-production environment. |
| High | Retention, secure deletion, and withdrawal are unspecified. | Approve a storage/retention/deletion/withdrawal plan and verify backups are covered. |
| Medium | No Git remote/backup is configured. | Store a reviewed project snapshot in an approved private remote or separate backup. |
| Medium | Live browser check, production HTTPS endpoint, and deployment log review were unavailable. | Verify on the target deployment environment before release. |
| Medium | Android release signing and endpoint deployment are not configured. | Build only after the final HTTPS API host and approved release signing method exist. |
| Medium | Process-local auth throttling and one-thread-per-SSE connection limit horizontal scale. | Accept for a small demo; redesign before multi-instance or higher traffic. |

## Recommendation behavior

Live recommendations remain transparent phrase matching with curated catalogue text. The concept and TF-IDF experiments are offline diagnostics; embedding experiments are not part of the production matcher. No recommendation is a probability, eligibility decision, guarantee of employment, or application submission. Verify current program details with the issuing authority.

## Submission checklist

- [x] Source code and Android client included.
- [x] Local user authentication and separate admin protection implemented.
- [x] Catalogue entries for ePASS, Cheyutha, PMAY-U 2.0, and NCS included.
- [x] Automated suite and Python compilation pass.
- [x] Architecture, schema, security, deployment, test, change, and pilot docs added.
- [x] Final-submission/demo guide added with synthetic test prompts and pilot status disclosure.
- [ ] Independent NCS human review.
- [ ] Supervisor/department approval and participant scope/consent decisions.
- [ ] Approved restricted evaluation storage and verified ACLs.
- [ ] Deployment log, HTTPS, MySQL recovery and deletion/withdrawal checks.
- [x] Android debug APK compiles successfully.
- [x] Install/run on Android emulator and verify registration and one recommendation request.
- [ ] Verify on a physical target device if required for submission.
- [ ] Final target-browser and Android release verification, including deployed HTTPS endpoint and release signing.

## Git handover

Work is on local branch `codex/pre-pilot-readiness`. No remote is configured, so this branch is not backed up remotely. Review `git diff` and commit the changes before submission if desired. Keep private review data and credentials outside Git.
