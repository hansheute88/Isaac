from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from sqlite_snapshot import snapshot


class SnapshotTest(unittest.TestCase):
    def test_committed_wal_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            source, saved = (Path(folder) / name for name in ('live', 'backup'))
            with closing(sqlite3.connect(source)) as live:
                live.execute('PRAGMA journal_mode=WAL')
                live.execute('CREATE TABLE memory(value)')
                live.execute("INSERT INTO memory VALUES ('Isaac')")
                live.commit()
                live.execute("INSERT INTO memory VALUES ('pending')")
                snapshot(source, saved)
                with closing(sqlite3.connect(saved)) as restored:
                    self.assertEqual(restored.execute('SELECT * FROM memory').fetchall(), [('Isaac',)])
                with self.assertRaises(FileExistsError):
                    snapshot(source, saved)

    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                snapshot(Path(folder) / 'missing', Path(folder) / 'backup')
            self.assertEqual(list(Path(folder).iterdir()), [])
