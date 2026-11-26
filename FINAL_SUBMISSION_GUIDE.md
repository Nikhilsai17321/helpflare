# HelpFlare final submission and demo guide

## What is ready to present

HelpFlare is ready to demonstrate as a software project: a browser finder and Android client use the same Flask API, users can register/sign in/sign out, and the catalogue currently includes ePASS, Cheyutha health coverage, PMAY-U 2.0 housing support, and National Career Service (NCS). Recommendations are leads based on phrase matching; they are not eligibility decisions or promises of service.

The automated test suite passed (38 tests on 26 November 2026), and an Android debug APK build has been recorded as successful. A previous emulator smoke test covered registration and an NCS recommendation, but a complete flow on the current build and a physical-phone test are not verified. Public deployment, HTTPS hosting, and Android release signing remain pending. The technical handover docs are in the project root.

**Project-owner decision (15 November 2026):** Demo/submission readiness approved. This decision covers presenting the software project only; it does not authorize participant recruitment, pilot data collection, or replace independent NCS or supervisor/department review.

## Suggested live demonstration

1. Start the local service using the Windows instructions in [README.md](README.md).
2. Open `http://127.0.0.1:5000`, create a demo account, sign in, and show sign-out/sign-in.
3. Try these non-personal example descriptions separately:
   - `I need help finding a job and improving my resume.` → NCS employment/career lead.
   - `I need housing support to build an affordable home in a city.` → PMAY-U 2.0 candidate.
   - `I need help paying for college fees.` → ePASS scholarship candidate.
   - `I need health coverage for treatment.` → Cheyutha health coverage candidate.
4. Open each result’s official source link and explain that current details and eligibility must be checked with the program authority.
5. If Android Studio is available, launch the emulator build and repeat one example through the Android client.
6. Show `/admin` only if you have configured a separate admin password; demonstrate that catalogue administration is separately protected.

For Android, build the debug APK using [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). The APK is for a controlled demo only. It needs a reachable backend; a temporary local Wi-Fi address works only on a network that can reach the laptop. No stable HTTPS host or domain is configured, and a physical-device check has not been done.

Use only the synthetic examples above. Do not enter real people's personal circumstances during a classroom demonstration.

## Be transparent about evaluation status

This submission is a technical/demo review. The proposed real-user pilot has **not** been authorized: independent NCS human review and supervisor/department decisions are pending. Do not describe synthetic benchmark results as real-world accuracy, and do not claim participant testing or formal approval.

## Remaining after submission

Before any future participant study: obtain the real approvals; define participant scope and consent; verify private storage/ACLs, logs, retention/withdrawal/deletion, and production-database recovery; then perform target-browser and Android release checks. Track the work in [PRE_PILOT_READINESS.md](PRE_PILOT_READINESS.md) and [PILOT_OPERATIONS.md](PILOT_OPERATIONS.md).
