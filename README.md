# HelpFlare

HelpFlare is a situation-first support discovery mini-project based on the existing project brief. A person describes what is happening; the service compares the description with a structured support catalogue and explains the keyword overlap, checks to make, documents to review, and source link.

The catalogue contains four possible leads: Telangana ePASS Post Matric Scholarships, Telangana Cheyutha health coverage, PMAY-U 2.0 housing support, and the National Career Service (NCS) for employment and career support. The first three were checked against official sources on 26 October 2026; NCS was checked on 14 November 2026. This is a starting point, not a complete catalogue or an eligibility decision. Confirm current rules, local availability, vacancies, and dates with the issuing authority.

The website and Android client require a user account. Users can create one from the sign-in screen; usernames are local to this installation, passwords need at least 12 characters, and password reset is not available. Signing in does not save recommendation descriptions.

## What is included

- Responsive website served by Flask, with live catalogue updates through Server-Sent Events.
- Native Android client in `android/`, using the same Flask recommendations API.
- SQLAlchemy data model for SQLite during local development and MySQL for the course deployment, including eligibility checks, documents, deadlines, application steps, and source verification details.
- User sign-in protects the finder and APIs. Catalogue administration uses the separate shared `HELPFLARE_ADMIN_PASSWORD`; admin access is disabled until it is configured.
- Published non-demo records require an HTTPS source and a verification date.
- Transparent keyword matching for live recommendations. Leads are ordered by keyword overlap; this is not a probability or eligibility score. Offline NLP experiments compare the phrase matcher, a curated concept lexicon, and a local TF-IDF text-similarity model; they do not change live ranking or save descriptions.
- Situation descriptions and optional eligibility answers are processed for the request and are not written to the database. Screening is preliminary and does not replace the issuer's eligibility decision.

## Project handover documents

- [System architecture](SYSTEM_ARCHITECTURE.md), [database schema](DATABASE_SCHEMA.md), and [security notes](SECURITY.md).
- [Test report](TEST_REPORT.md), [deployment guide](DEPLOYMENT_GUIDE.md), and [change log](CHANGELOG.md).
- [Final submission/demo guide](FINAL_SUBMISSION_GUIDE.md), [pre-pilot readiness audit](PRE_PILOT_READINESS.md), [pilot operations checklist](PILOT_OPERATIONS.md), and [approval draft](PILOT_APPROVAL_DRAFT.md). Pilot recruitment/data collection remain unauthorized until human and department approvals are recorded.

## Run the website on Windows

Open PowerShell in this folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Set a long admin password in PowerShell, apply the database migration once, then start Flask. A new database starts with four published leads: ePASS, Cheyutha, PMAY-U 2.0, and National Career Service. An existing database replaces only the two original HelpFlare demo rows and preserves other records. SQLite is the zero-setup local default; the submitted project uses MySQL, so use the MySQL option below for the course setup.

```powershell
$env:HELPFLARE_ADMIN_PASSWORD = 'your-new-password'
python manage_db.py
python app.py
```

Open `http://127.0.0.1:5000` to create a user account or sign in. Open `/admin` separately to manage the catalogue with the configured admin password. User passwords are stored as hashes; situation descriptions remain unsaved. User accounts do not have email verification or password reset, so users must keep their password safe. The app does not load `.env` files automatically.

## Small deployment (WSGI)

Initialize the database before starting the WSGI server. Configure a stable secret, a unique admin password, and secure cookies; terminate HTTPS in a reverse proxy in front of Waitress:

```powershell
$env:HELPFLARE_ADMIN_PASSWORD = 'a-long-unique-password'
$env:HELPFLARE_SECRET_KEY = 'a-stable-random-secret'
$env:HELPFLARE_COOKIE_SECURE = 'true'
$env:HELPFLARE_BEHIND_PROXY = 'true'
python manage_db.py
waitress-serve --listen=127.0.0.1:8000 --threads=32 wsgi:app
```

With `HELPFLARE_BEHIND_PROXY=true`, place exactly one trusted proxy in front of Waitress and configure it to overwrite/append the forwarding headers; never expose port 8000 publicly. Admin login allows five attempts per client IP per 15 minutes. Keep the database private to the app. This is for a small pilot: each open `/api/events` stream uses a server thread, so move event delivery to a shared broker or polling before increasing traffic or running multiple instances. Back up the database and verify restoration before handling production data.

## Run with MySQL

Install Docker Desktop, then start the local MySQL container:

```powershell
docker compose up -d db
```

Wait until the container reports healthy. In the same PowerShell session, select the MySQL database, apply the migration, and start Flask:

```powershell
$env:DATABASE_URL = 'mysql+pymysql://helpflare:local-only-change-me@127.0.0.1:3306/helpflare'
$env:HELPFLARE_ADMIN_PASSWORD = 'replace-with-a-long-random-password'
python manage_db.py
python app.py
```

The Docker database credentials are for local development only. The Compose port is bound to localhost; do not expose it or reuse those credentials on a deployed server. `manage_db.py` applies the tracked schema migration and preserves legacy account tables; the web app no longer mutates the schema at startup. Run the migration command once before starting app workers. The optional `HELPFLARE_SECRET_KEY` keeps the CSRF session cookie valid across restarts; it is not a login credential.

If Docker is unavailable, continue with SQLite for the first demo. To switch databases later, stop the app, set `DATABASE_URL` to the MySQL URL, start MySQL, and run the app again. SQLite records are not copied automatically.

## Publish verified catalogue records

1. Open `http://127.0.0.1:5000/admin`.
2. Add the program's official name, description, region, situation phrases, eligibility checks, document list, official HTTPS URL, and the date you checked it. Choose a structured screening profile only when that profile matches the verified program rules; otherwise leave it on manual confirmation.
3. Publish. Open website sessions receive the catalogue update and refresh their current results.
4. Delete the illustrative examples after adding real entries.

The support finder requires a user account. User login is separate from catalogue administration, which requires the configured shared password and a CSRF token. User passwords must be at least 12 characters and are stored as hashes. Account creation and sign-in are limited to five attempts per client IP per 15 minutes in a single server process. Password reset and email verification are not implemented. Use a long, unique admin password and keep the server on a trusted network; enable `HELPFLARE_COOKIE_SECURE=true` when serving over HTTPS.

## Run the Android app

1. Start the Flask service as above.
2. Open the `android` folder in Android Studio.
3. Let Gradle sync, start an Android emulator, and run the `app` configuration.

The Android app provides account creation and sign-in, then uses the same authenticated recommendations API as the website. The session lasts for the current app process; sign in again after fully closing and reopening the app.

Android Studio selects its bundled Java runtime automatically. For PowerShell builds, set `JAVA_HOME` to the `jbr` folder inside your Android Studio installation before running Gradle:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
```

The debug app targets `http://10.0.2.2:5000`, the Android emulator's route to the computer running Flask. On a physical phone, use a computer and phone on the same trusted Wi-Fi network. In a second PowerShell window, allow Flask to listen on the local network:

```powershell
$env:HOST = '0.0.0.0'
python manage_db.py
python app.py
```

Then set the host computer's LAN address when building:

```powershell
cd android
.\gradlew.bat assembleDebug -PhelpflareDebugApiUrl='http://192.168.1.20:5000'
```

Replace the sample address with the host computer's LAN address. Binding to `0.0.0.0` exposes the development service to devices on that network; use a trusted private network and don't send sensitive details over this local HTTP connection. For a release build, provide the deployed HTTPS API URL:

```powershell
.\gradlew.bat assembleRelease -PhelpflareReleaseApiUrl='https://your-api-domain.example'
```

The release manifest disables cleartext HTTP. The release build fails unless `helpflareReleaseApiUrl` is set to a deployed HTTPS API URL; replace the example with your real service before producing a release APK.

## API and data notes

- `POST /api/recommendations`, `GET /api/catalog`, and `GET /api/events` require a signed-in user. Recommendations accept `situation`, an optional `region`, and optional structured `eligibility_answers`; when region is omitted, region-limited leads can still appear and show their coverage area. Descriptions and answers are not saved.
- `GET /api/auth/session` provides the CSRF token and sign-in state. `POST /api/auth/register`, `/api/auth/login`, and `/api/auth/logout` manage user sessions. The app stores username and password hash only; it does not store recommendation descriptions.
- Recommendation responses include matched phrases and a preliminary status (`no_conflict_found`, `possible_conflict`, or `needs_check`). Results are ordered by a simple keyword-overlap rule. The API does not return a match percentage or a probability of relevance or eligibility; screening does not decide eligibility.
- `GET /api/admin/programs` and catalogue changes require an admin password configured through `HELPFLARE_ADMIN_PASSWORD`, a signed admin session, and CSRF tokens.
- `GET /api/health` remains public for service monitoring and returns `503` when the database or catalogue table is unavailable. Saved cases, email-based password reset, application submission, official eligibility decisions, and push notifications are not implemented.
- Verify program rules and dates against their issuing authorities. Demo entries are fictional examples and have no official source.

## Run the offline NLP experiment

Start HelpFlare once with the intended `DATABASE_URL` so its database is initialized. In a second PowerShell window, from the project folder, run `python nlp_experiment.py`. The script compares the exact-phrase matcher, curated concept lexicon, and local TF-IDF text-similarity model on 44 hand-labeled synthetic examples. TF-IDF is a lightweight statistical text-matching baseline, not a generative AI model. To also evaluate semantic embeddings locally, install [Ollama](https://ollama.com/download), run `ollama pull nomic-embed-text`, then use `python nlp_experiment.py --local-embeddings`. This optional evaluation calls only the local Ollama endpoint at `127.0.0.1` and compares user descriptions with individual catalogue need phrases; the model must be downloaded before first use. On synthetic cases, it reports metrics at several similarity cutoffs to show the tradeoff; these exploratory results are not a production threshold. Concept aliases have been revised while reviewing this synthetic benchmark, so their scores are in-sample diagnostics, not independent validation. The script reports precision/recall and exact-label agreement, reads the published catalogue directly without running database initialization, writes no user descriptions, and does not change website or Android recommendations.

### Blind review and score interpretation

The checked-in `nlp_review_template.csv` contains opaque case IDs and descriptions only; it omits the synthetic group, expected programs, and author rationale. Give a copy to a reviewer who did not write the benchmark labels. For each row, enter exact published program names separated by semicolons, or `none`; add a short rationale and a non-identifying reviewer code. Judge whether the described need merits surfacing the program as a lead, not whether the person is eligible. Use the published catalogue and its official links when making that judgment.

`nlp_dev_cases.json` is a separate, synthetic development set for the concept extractor. Its expected concepts are checked by the NLP unit tests; it is development data and must not be presented as an independent accuracy estimate.

Run the completed copy with `python nlp_experiment.py --review-csv nlp_review_completed.csv`. The evaluator checks that every case is reviewed, IDs are unique, labels match currently published programs, and rationale/reviewer code are present. It reports the label source and refuses incomplete sheets. A reviewer code is recorded as an audit aid; the script cannot verify reviewer independence.

For an independent synthetic check, give a new reviewer a copy of [nlp_holdout_template.csv](nlp_holdout_template.csv), without sharing prior scores or labels. From PowerShell, make the working copy with `Copy-Item .\nlp_holdout_template.csv .\nlp_holdout_completed.csv -Force`, then have the reviewer fill `reviewer_programs` with exact published program names separated by semicolons or `none`, plus a short rationale and reviewer code. Keep the descriptions and IDs unchanged, then evaluate it with `python nlp_experiment.py --holdout-csv nlp_holdout_completed.csv`. The evaluator checks each reviewed row against the frozen template. The existing 24-case set has now informed matcher development, so post-change scores on it are exploratory and it is no longer an untouched holdout.

Use [nlp_fresh_holdout_reviewer_copy.csv](nlp_fresh_holdout_reviewer_copy.csv) for a new blind review, without showing the reviewer prior scores or AI draft labels. The reviewer should fill exact published program names separated by semicolons, or `none`, plus a short rationale and non-identifying reviewer code; keep IDs and descriptions unchanged. Save the reviewed file as `nlp_fresh_holdout_completed.csv`, then run `python nlp_experiment.py --fresh-holdout-csv nlp_fresh_holdout_completed.csv`. To create a working copy first, use `Copy-Item .\nlp_fresh_holdout_template.csv .\nlp_fresh_holdout_completed.csv`. This fresh synthetic set still does not estimate real-world accuracy.

The current `nlp_fresh_holdout_completed.csv` and `nlp_fresh_holdout_ai_draft.csv` contain AI-generated draft labels for workflow demonstration only. Do not share either with an independent reviewer; replace the completed file with genuine reviewer labels before reporting human-reviewed results.

For post-development validation, use [nlp_validation_holdout_reviewer_copy.csv](nlp_validation_holdout_reviewer_copy.csv), without showing prior labels or predictions. After the reviewer fills all three review columns and saves `nlp_validation_holdout_completed.csv`, run `python nlp_experiment.py --validation-holdout-csv nlp_validation_holdout_completed.csv`. The blank validation template is `nlp_validation_holdout_template.csv`.

The current `nlp_validation_holdout_completed.csv` and `nlp_validation_holdout_ai_draft.csv` contain AI-generated draft labels for workflow demonstration only. Do not share them with an independent reviewer; replace the completed file with genuine reviewer labels before reporting human-reviewed results.

`nlp_holdout_ai_draft.csv` contains AI-generated labels and rationales for workflow demonstration only. Its `AI-DRAFT` marker makes the evaluator print a warning; these labels are not independent and must not be reported as holdout validation. Do not share this draft with an independent reviewer.

The `AI-DRAFT` reviewer code is reserved for machine-generated labels and causes the evaluator to mark scores as draft-only. Other reviewer codes are recorded as supplied; reviewer independence remains a human assertion that the script cannot verify.

The human-reviewed CSV supplied for this run used category labels, so they were mapped to exact catalogue names in `nlp_holdout_human_review.csv`; its source file was left unchanged.

Independent labels can check the synthetic scenarios, but the descriptions are still synthetic. Even reviewed scores do not establish real-world accuracy. A real-user pilot requires consent, de-identification, independent review, and separate holdout data; see [REAL_WORLD_EVALUATION.md](REAL_WORLD_EVALUATION.md) and the blank [nlp_pilot_template.csv](nlp_pilot_template.csv). No participant data has been collected or placed in this repository. The evaluator refuses pilot CSV paths inside the project, but human review is still needed to confirm consent and de-identification.

## Suggested next phase

With project approval, collect and independently label a held-out, consented, de-identified sample from intended users using [REAL_WORLD_EVALUATION.md](REAL_WORLD_EVALUATION.md). Then evaluate the unchanged matcher against those labels before considering a trained NLP model or production integration.
