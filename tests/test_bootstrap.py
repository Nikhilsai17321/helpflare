import os

os.environ["DATABASE_URL"] = "sqlite://"

from app import engine, migrate_database


migrate_database(engine)
