# HelpFlare test report

**Run date:** 15 November 2026  
**Result:** Passed

## Automated checks

Command:

```powershell
python -m unittest discover -s tests -v
```

Result: **37 tests passed**. Coverage includes authentication and CSRF, admin protections, input/eligibility validation, phrase and region matching, NCS job/resume/job-fair relevance, offline NLP behavior, pilot CSV/privacy/freeze checks, and synthetic SQLite backup/restore.

Python source compilation:

```powershell
python -m py_compile app.py matching.py nlp_experiment.py manage_db.py wsgi.py
```

Result: passed.

## Environment facts

- Local SQLite catalogue: four published programs; catalogue matches `nlp_pilot_freeze.json`.
- Pilot evaluator intentionally stops because NCS human review and supervisor/department approval are pending.
- The backup test uses a temporary synthetic database; it does not verify backups of the actual application database or MySQL.
- No live browser, deployed HTTPS endpoint, production log pipeline, or Android release build was verified in this run.
- Android debug build: `assembleDebug` passed offline with Gradle 9.6 and Android Studio JBR, after setting `ANDROID_HOME` and `ANDROID_SDK_ROOT` to `C:\Users\saik4\AppData\Local\Android\Sdk`. The resulting APK is `android/app/build/outputs/apk/debug/app-debug.apk` (902,373 bytes).
- The first build attempt failed because the shell had an inaccessible sandbox SDK path. With the actual SDK path, Gradle completed successfully. `adb devices` could not start the local ADB server in this environment, so installing/running the APK on an emulator or device was not verified.

## Interpretation

Passing unit/integration tests show the covered behaviors work in the test environment. They do not establish live deployment security, external service availability, real-world recommendation accuracy, participant privacy, or eligibility.
