import sqlite3
import tempfile
import unittest
from pathlib import Path


class SQLiteRecoveryChecks(unittest.TestCase):
    def test_sqlite_online_backup_restores_data_from_temporary_database(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "source.db"
            backup_path = Path(directory) / "backup.db"
            restored_path = Path(directory) / "restored.db"

            source = sqlite3.connect(source_path)
            try:
                source.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
                source.execute("INSERT INTO sample (value) VALUES ('synthetic backup check')")
                source.commit()
                backup = sqlite3.connect(backup_path)
                try:
                    source.backup(backup)
                finally:
                    backup.close()
            finally:
                source.close()

            backup = sqlite3.connect(backup_path)
            restored = sqlite3.connect(restored_path)
            try:
                backup.backup(restored)
            finally:
                backup.close()
                restored.close()

            restored = sqlite3.connect(restored_path)
            try:
                self.assertEqual(
                    restored.execute("SELECT value FROM sample WHERE id = 1").fetchone()[0],
                    "synthetic backup check",
                )
            finally:
                restored.close()


if __name__ == "__main__":
    unittest.main()
