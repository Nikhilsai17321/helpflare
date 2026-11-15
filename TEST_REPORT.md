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
- A local Android debug build was attempted with Gradle 9.6, offline and without the daemon; Gradle could not connect to its single-use daemon and failed before compilation. The failure appears environmental, so the current Android source/build is not verified by this run.

## Interpretation

Passing unit/integration tests show the covered behaviors work in the test environment. They do not establish live deployment security, external service availability, real-world recommendation accuracy, participant privacy, or eligibility.
