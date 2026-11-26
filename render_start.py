import os

from waitress import serve

from app import app, migrate_database


migrate_database()
serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "10000")), threads=16)
