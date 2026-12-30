"""SQLite schema tests for the Phase 9 creative workspace."""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import store
from studio.design import db

TABLES = {
    "design_projects", "design_versions", "selection_masks", "generation_history",
    "marketing_projects", "marketing_templates", "brand_kits", "campaigns",
    "processing_jobs", "model_usage", "user_quotas", "approved_designs",
}


class DesignDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(self.tmp.name) / "data"))
        self.enterContext(patch.dict(os.environ, {"DHAAGA_DESIGN_DB": ""}, clear=False))
        self.path = Path(self.tmp.name) / "data" / "design.sqlite"

    def test_schema_is_idempotent_wal_and_owner_scoped(self):
        for _ in range(2):
            conn = db.database()
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            names = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            self.assertTrue(TABLES.issubset(names))
            for name in TABLES:
                cols = {row[1] for row in conn.execute(f"PRAGMA table_info({name})")}
                self.assertIn("owner_id", cols, name)
                self.assertIn("created", cols, name)
            conn.close()
        self.assertEqual(db.db_path(), self.path)
        self.assertTrue(self.path.exists())
        self.assertFalse((Path(self.tmp.name) / "data" / "auth.sqlite").exists())

    def test_custom_database_path(self):
        custom = Path(self.tmp.name) / "nested" / "creative.sqlite"
        self.enterContext(patch.dict(os.environ, {"DHAAGA_DESIGN_DB": str(custom)}))
        self.assertEqual(db.db_path(), custom.resolve())
        conn = db.database()
        conn.close()
        self.assertTrue(custom.exists())
        self.assertTrue(os.path.samefile(db.db_path(), custom))
        conn = sqlite3.connect(str(custom))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM design_projects").fetchone()[0], 0
            )
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
