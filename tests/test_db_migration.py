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
            sync_config_columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(media_sync_config)"
                )
            }
            sync_state_columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(media_sync_state)"
                )
            }
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            connection.close()
            self.assertIn("image_extensions", columns)
            self.assertIn("data_extensions", columns)
            self.assertIn("media_sync_config", tables)
            self.assertIn("media_sync_state", tables)
            self.assertIn("media_sync_entries", tables)
            self.assertIn("cron_expression", sync_config_columns)
            self.assertIn("cron_last_run_at", sync_state_columns)
            self.assertEqual(version, 8)

    def test_existing_media_sync_tables_get_cron_columns(self) -> None:
        with tempfile.TemporaryDirectory(prefix="strmbank-migration-cron-") as tmp:
            db_path = Path(tmp) / "strmbank.db"
            connection = sqlite3.connect(db_path)
            connection.execute(
                "CREATE TABLE media_sync_config (id INTEGER PRIMARY KEY, "
                "source_path TEXT NOT NULL, output_dir TEXT NOT NULL, "
                "extensions TEXT NOT NULL, image_extensions TEXT NOT NULL DEFAULT '', "
                "data_extensions TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE media_sync_state (id INTEGER PRIMARY KEY, "
                "last_event_id INTEGER NOT NULL DEFAULT 0, "
                "last_event_time INTEGER NOT NULL DEFAULT 0, full_last_at TEXT, "
                "full_last_status TEXT NOT NULL DEFAULT 'never', "
                "full_last_message TEXT NOT NULL DEFAULT '', full_ok_at TEXT, "
                "incremental_last_at TEXT, "
                "incremental_last_status TEXT NOT NULL DEFAULT 'never', "
                "incremental_last_message TEXT NOT NULL DEFAULT '', "
                "updated_at TEXT NOT NULL)"
            )
            connection.commit()
            connection.close()
            init_db(db_path)
            connection = sqlite3.connect(db_path)
            config_columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(media_sync_config)"
                )
            }
            state_columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(media_sync_state)"
                )
            }
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            connection.close()
            self.assertIn("cron_expression", config_columns)
            self.assertIn("cron_last_run_at", state_columns)
            self.assertEqual(version, 8)


if __name__ == "__main__":
    unittest.main()
