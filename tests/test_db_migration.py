from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.db import init_db


class DatabaseMigrationTests(unittest.TestCase):
    def test_existing_library_table_gets_sync_columns_and_tables(self) -> None:
        with tempfile.TemporaryDirectory(prefix="strmbank-migration-") as tmp:
            db_path = Path(tmp) / "strmbank.db"
            connection = sqlite3.connect(db_path)
            connection.execute(
                "CREATE TABLE libraries (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
            )
            connection.commit()
            connection.close()

            init_db(db_path)

            connection = sqlite3.connect(db_path)
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(libraries)")
            }
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            connection.close()
            self.assertIn("image_extensions", columns)
            self.assertIn("data_extensions", columns)
            self.assertIn("media_sync_config", tables)
            self.assertIn("media_sync_state", tables)
            self.assertIn("media_sync_entries", tables)
            self.assertEqual(version, 7)


if __name__ == "__main__":
    unittest.main()
