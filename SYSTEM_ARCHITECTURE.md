# HelpFlare system architecture

## Overview

HelpFlare is a small Flask application with a browser client and a native Android client. Both clients call the same JSON API. The live matcher compares user-entered situations with the support-program catalogue and returns possible leads, matched phrases, checks, and official links. It does not decide eligibility.

```text
Browser / Android
       │ HTTP + JSON (authenticated session)
       ▼
Flask routes (app.py) ── matching.py ── SQLAlchemy
       │                                  │
       ├── Admin catalogue routes          └── SQLite (local) / MySQL (deployment)
       └── Health endpoint

Offline evaluation (nlp_experiment.py) ── read-only catalogue query
       └── frozen code/catalogue checks + reviewer CSV → aggregate report
```

## Main components

- `app.py`: web pages, account and admin authentication, API validation, database access, and health status.
- `matching.py`: shared live phrase and region matching rules.
- `templates/`, `static/`: responsive browser UI and client-side API behavior.
- `android/app/`: Java Android client; it uses the same API and catalogue.
- `manage_db.py`: explicit schema migration/bootstrap; run before serving the app.
- `wsgi.py`: WSGI application entry point for Waitress.
- `nlp_experiment.py`: offline diagnostics and gated, read-only reviewer evaluation. Its TF-IDF/concept experiments do not alter production recommendations.

## Request/data flow

1. User registers or signs in; password hashes are stored in `user_accounts`.
2. The client posts a situation and optional region/eligibility answers to `/api/recommendations`.
3. The API validates the request, loads published catalogue rows, runs the shared matcher, and returns candidate leads.
4. Situation text and answers are not stored. Catalogue edits require separate admin authentication and CSRF protection.
5. The offline pilot evaluator reads the catalogue and reviewer CSV, after checksum/catalogue/privacy gate checks; it does not write to application tables.

## Runtime and deployment limits

SQLite is the zero-setup local default. MySQL is supported for deployment. Waitress should be behind HTTPS termination, bound to loopback, and not publicly exposed. The current Server-Sent Events endpoint uses one server thread per open stream; use a shared broker or polling before multi-instance/high-volume operation. See [deployment guide](DEPLOYMENT_GUIDE.md).

## Trust boundaries

User text, JSON payloads, CSV files, catalogue edits, environment variables, and forwarded proxy headers are untrusted inputs. Validation and authorization are performed server-side. The pilot freeze JSON is a consistency check, not a signed/tamper-proof approval record.
