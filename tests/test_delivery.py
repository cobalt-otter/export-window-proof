"""Exercise the real writer with a short write and two competing CLI runs."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ReportDelivery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.target = self.folder / "review.html"
        self.args = ["examples/review.json", "--json", "--html", str(self.target)]

    @unittest.skipUnless(os.name == "posix", "requires POSIX file-size limits")
    def test_partial_disk_write_leaves_destination_free_for_retry(self):
        # The limit applies only to files written by this one child, never to the shell.
        limited = """
import resource, runpy, signal
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (512, 512))
runpy.run_module("windowproof", run_name="__main__")
"""
        fail = subprocess.run([sys.executable, "-B", "-c", limited, *self.args],
                              cwd=ROOT, capture_output=True, timeout=20)
        self.assertEqual(fail.returncode, 2, fail.stderr)
        self.assertEqual(fail.stdout, b"")
        self.assertEqual(json.loads(fail.stderr)["status"], "invalid")
        self.assertEqual(list(self.folder.iterdir()), [])
        retry = subprocess.run([sys.executable, "-B", "-m", "windowproof", *self.args],
                               cwd=ROOT, capture_output=True, timeout=20)
        self.assertEqual(retry.returncode, 1, retry.stderr)
        self.assertTrue(self.target.read_text(encoding="utf-8").strip().endswith("</html>"))

    def test_competing_writers_publish_only_one_complete_report(self):
        runs = [subprocess.Popen([sys.executable, "-B", "-m", "windowproof", *self.args,
                                  "--lang", lang], cwd=ROOT, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE) for lang in ("en", "zh")]
        outputs = [run.communicate(timeout=20) for run in runs]
        self.assertEqual(sorted(run.returncode for run in runs), [1, 2], outputs)
        html = self.target.read_text(encoding="utf-8")
        self.assertTrue(html.strip().endswith("</html>"))
        self.assertIn('lang="en"' if runs[0].returncode == 1 else 'lang="zh-CN"', html)
        self.assertEqual(list(self.folder.iterdir()), [self.target])

    def test_interrupt_before_publication_cleans_staging_file(self):
        from windowproof.delivery import save_html

        def interrupt(_):
            self.assertFalse(self.target.exists())
            raise KeyboardInterrupt

        with patch("os.fsync", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            save_html(self.target, "unfinished")
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_no_clobber_if_destination_appears_during_write(self):
        from windowproof.delivery import save_html

        def another_writer(_):
            self.target.write_bytes(b"earlier report")

        with patch("os.fsync", side_effect=another_writer), self.assertRaises(FileExistsError):
            save_html(self.target, "replacement")
        self.assertEqual(self.target.read_bytes(), b"earlier report")
        self.assertEqual(list(self.folder.iterdir()), [self.target])
