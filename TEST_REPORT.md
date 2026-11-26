# HelpFlare test report

**Run date:** 26 November 2026
**Result:** Passed

## Automated checks

Command:

```powershell
python -m unittest discover -s tests -v
```

Result: **38 tests passed**. Coverage includes authentication and CSRF, admin protections, input/eligibility validation, phrase and region matching, NCS job/resume/job-fair relevance, offline NLP behavior, pilot CSV/privacy/freeze checks, and synthetic SQLite backup/restore.

Python source compilation:

```powershell
python -m py_compile app.py matching.py nlp_experiment.py manage_db.py wsgi.py
```

Result: passed.

## Environment facts

- Local SQLite catalogue: four published programs; catalogue matches `nlp_pilot_freeze.json`.
- Pilot evaluator intentionally stops because NCS human review and supervisor/department approval are pending.
- The backup test uses a temporary synthetic database; it does not verify backups of the actual application database or MySQL.
- No public HTTPS endpoint, production log pipeline, or signed Android release was verified in this run. The owner has no domain or hosting account configured.
- Android debug build: the latest recorded `assembleDebug` succeeded with Gradle 9.6 and Android Studio JBR, using `ANDROID_HOME` and `ANDROID_SDK_ROOT` at `C:\Users\saik4\AppData\Local\Android\Sdk`. A LAN demo build used a temporary Wi-Fi address; it is not a stable or public endpoint.
- A previous emulator smoke test passed against an earlier debug build. A complete sign-in/recommendation flow on the current build is not verified. The emulator could not be relaunched in the latest environment, and no physical phone was tested.
- Release signing, stable HTTPS API configuration, production database backup/restore, and public hosting remain pending.

## Interpretation

Passing unit/integration tests show the covered behaviors work in the test environment. They do not establish live deployment security, external service availability, real-world recommendation accuracy, participant privacy, or eligibility. Participant recruitment and pilot data collection remain unauthorized.
