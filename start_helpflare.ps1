$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:HOST = '127.0.0.1'
$env:PORT = '5000'
$env:FLASK_DEBUG = '0'
& python manage_db.py
if ($LASTEXITCODE -ne 0) { throw "HelpFlare database migration exited with code $LASTEXITCODE." }
Write-Host 'Starting HelpFlare on http://127.0.0.1:5000. Keep this window open while using the application.'
& python app.py
if ($LASTEXITCODE -ne 0) { throw "HelpFlare exited with code $LASTEXITCODE." }
