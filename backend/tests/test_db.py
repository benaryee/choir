"""The database file is shared by separate processes (the API and the worker)."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from app import db
from app.config import get_settings

# Everything is loaded first and the database is first touched at the moment
# given, so that the processes really do reach it together.
_HEAD = (
    "import sys, time\n"
    "from app.jobs import get_job_store\n"
    "from app.models import Job\n"
    "store = get_job_store()\n"
    "time.sleep(max(0, float(sys.argv[2]) - time.time()))\n"
)
_ARRIVE = _HEAD + 'store.save(Job(id=sys.argv[1], filename="x.pdf"))\n'
_CHANGE = _HEAD + (
    "for _ in range(100):\n"
    '    store.update("shared", lambda job: setattr(job, "page_count", job.page_count + 1))\n'
)
_REPORT = _HEAD + 'print(store.get("shared").page_count, len(store.list_jobs()))\n'


class StartingUp(unittest.TestCase):
    def test_waits_while_another_process_is_still_setting_the_file_up(self):
        """Switching a new file's journal mode fails at once, without waiting,
        if another connection is in the middle of writing to it. The API and
        the worker start together, so that must not be an error."""
        settings = get_settings()
        original = settings.data_dir
        settings.data_dir = Path(tempfile.mkdtemp(prefix="choir-tests-db-"))
        other = sqlite3.connect(settings.database_path, isolation_level=None, check_same_thread=False)
        other.execute("BEGIN IMMEDIATE")
        other.execute("CREATE TABLE in_the_way (x)")
        finishing = threading.Timer(1.0, lambda: other.execute("COMMIT"))
        finishing.start()
        try:
            started = time.monotonic()
            with db.reading() as conn:
                mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
            self.assertGreater(time.monotonic() - started, 0.5)  # it waited for the other
            self.assertEqual(mode, "wal")
            self.assertLessEqual({"users", "sessions", "jobs", "practice"}, tables)
        finally:
            finishing.join()
            other.close()
            settings.data_dir = original


class SeveralProcesses(unittest.TestCase):
    def together(self, script: str, env: dict, count: int = 6) -> None:
        """Run ``script`` in ``count`` processes at once; all must finish cleanly."""
        go = str(time.time() + 3)
        running = [
            subprocess.Popen(
                [sys.executable, "-c", script, f"own-{n}", go],
                env=env, stderr=subprocess.PIPE, text=True,
            )
            for n in range(count)
        ]
        errors = [process.communicate()[1] for process in running]
        self.assertEqual([process.returncode for process in running], [0] * count, errors)

    def test_starting_together_on_a_new_database_then_writing_at_once(self):
        env = dict(os.environ, DATA_DIR=tempfile.mkdtemp(prefix="choir-tests-db-"))
        # Nothing has opened this file yet: every process has to set it up.
        self.together(_ARRIVE, env)
        subprocess.run([sys.executable, "-c", _ARRIVE, "shared", "0"], env=env, check=True)
        # Then all of them change the same job; no change may be lost.
        self.together(_CHANGE, env)
        seen = subprocess.run(
            [sys.executable, "-c", _REPORT, "-", "0"], env=env, capture_output=True, text=True
        )
        self.assertEqual(seen.stdout.split(), ["600", "7"], seen.stderr)


if __name__ == "__main__":
    unittest.main()
