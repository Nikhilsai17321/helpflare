# HelpFlare deployment guide

## Local Windows demo

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:HELPFLARE_ADMIN_PASSWORD = 'use-a-unique-long-secret'
python manage_db.py
python app.py
```

Open `http://127.0.0.1:5000`. Create an account or sign in. The development server is for local/demo use only.

## Small WSGI deployment

Use a private database, strong environment secrets, HTTPS termination at a trusted reverse proxy, and Waitress bound to loopback:

```powershell
$env:HELPFLARE_ADMIN_PASSWORD = 'use-a-unique-long-secret'
$env:HELPFLARE_SECRET_KEY = 'use-a-stable-random-secret'
$env:HELPFLARE_COOKIE_SECURE = 'true'
$env:HELPFLARE_BEHIND_PROXY = 'true'
python manage_db.py
waitress-serve --listen=127.0.0.1:8000 --threads=32 wsgi:app
```

Keep port 8000 private; configure exactly one trusted proxy to set forwarding headers, and verify HTTPS, cookie flags, logs, database permissions, and recovery on the target host. This small deployment uses a thread per open SSE stream and process-local throttling; it is not configured for horizontal scaling.

## Database selection

Local default: SQLite at `instance/helpflare.db`. MySQL is supported via `DATABASE_URL`, e.g. `mysql+pymysql://.../helpflare`. Keep credentials in the environment, not source control. Run `python manage_db.py` once after selecting the database and before starting workers. Switching SQLite and MySQL does not copy data automatically.

## Android

Use Android Studio and the bundled JBR. For a debug build, the emulator points to `10.0.2.2`. Release build requires a real HTTPS API URL and approved signing configuration. Do not ship a debug build as a production release.

PowerShell debug build (adjust the SDK location if Android Studio uses a different path):

```powershell
$env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
cd android
.\gradlew.bat --offline --no-daemon assembleDebug
```

The debug APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`. A prior debug build and an earlier emulator smoke test were verified, but a complete sign-in/recommendation flow on the latest build and a physical-device check are not verified. The emulator could not be relaunched in the latest environment. There is no stable HTTPS API URL, public host, domain, or release signing configuration, so this APK is for local demonstration only.

## Release checks

- Run the automated tests and Python compilation listed in `TEST_REPORT.md`.
- Verify health, login/logout, recommendations, admin access, and official links on the target deployment.
- Confirm secrets, database backups/restoration, access controls, HTTPS, and log redaction.
- Confirm current support-program rules and source links.
- Do not begin a participant pilot until `PILOT_OPERATIONS.md` and `PILOT_APPROVAL_DRAFT.md` conditions are genuinely completed.
