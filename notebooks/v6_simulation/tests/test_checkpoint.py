import os
import tempfile
import unittest
from pathlib import Path

from v6_simulation import checkpoint

SIGNATURE = {"version": 2, "week": 2}


def snapshot(tick):
    return {"version": checkpoint.VERSION, "prefix": "rtest", "signature": SIGNATURE,
            "states": {"F1": {}}, "tick": tick}


class TestCheckpointFiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "checkpoint.pkl"

    def tearDown(self):
        self.dir.cleanup()

    def test_save_keeps_previous_and_reports_size(self):
        size = checkpoint.save_atomic(self.path, snapshot(1))
        self.assertEqual(size, self.path.stat().st_size)
        checkpoint.save_atomic(self.path, snapshot(2))
        self.assertEqual(checkpoint.load(self.path, SIGNATURE)["tick"], 2)
        self.assertEqual(checkpoint._read(checkpoint.previous_path(self.path))["tick"], 1)

    def test_corrupt_latest_falls_back_to_previous(self):
        checkpoint.save_atomic(self.path, snapshot(1))
        checkpoint.save_atomic(self.path, snapshot(2))
        self.path.write_bytes(b"\x80\x05truncated")
        self.assertEqual(checkpoint.load(self.path, SIGNATURE)["tick"], 1)

    def test_interrupted_save_still_counts_as_existing(self):
        checkpoint.save_atomic(self.path, snapshot(1))
        checkpoint.save_atomic(self.path, snapshot(2))
        # Simulate a crash between "latest -> .prev" and "temp -> latest".
        os.unlink(self.path)
        self.assertTrue(checkpoint.exists(self.path))
        self.assertEqual(checkpoint.load(self.path, SIGNATURE)["tick"], 1)

    def test_signature_mismatch_is_incompatible_and_archived(self):
        checkpoint.save_atomic(self.path, snapshot(1))
        checkpoint.save_atomic(self.path, snapshot(2))
        with self.assertRaises(checkpoint.IncompatibleCheckpoint):
            checkpoint.load(self.path, {"version": 2, "week": 3})
        archived = checkpoint.archive_incompatible(self.path)
        self.assertTrue(archived.exists())
        self.assertFalse(checkpoint.exists(self.path))
        self.assertEqual(len(list(Path(self.dir.name).glob("*.incompatible-*"))), 2)


if __name__ == "__main__":
    unittest.main()
