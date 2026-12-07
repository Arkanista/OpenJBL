"""Unit tests for single-instance locking and local activation IPC."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from openjbl.single_instance import SingleInstanceGuard


class SingleInstanceTests(unittest.TestCase):
    def test_primary_blocks_second_instance_and_receives_show(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            g1 = SingleInstanceGuard(runtime_dir=tmpdir)
            g2 = SingleInstanceGuard(runtime_dir=tmpdir)
            try:
                self.assertTrue(g1.acquire())
                self.assertIsNotNone(g1.server_fileno)

                self.assertFalse(g2.acquire(activate_existing=True))
                cmds = g1.poll_commands()
                self.assertEqual(cmds, ["SHOW"])
            finally:
                g2.release()
                g1.release()

    def test_second_instance_minimized_sends_ping(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            g1 = SingleInstanceGuard(runtime_dir=tmpdir)
            g2 = SingleInstanceGuard(runtime_dir=tmpdir)
            try:
                self.assertTrue(g1.acquire())
                self.assertFalse(g2.acquire(activate_existing=False))
                self.assertEqual(g1.poll_commands(), ["PING"])
            finally:
                g2.release()
                g1.release()

    def test_stale_socket_recovered_when_unlocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            stale_sock = Path(tmpdir) / "openjbl.sock"
            stale_sock.write_text("stale", encoding="utf-8")

            guard = SingleInstanceGuard(runtime_dir=tmpdir)
            try:
                self.assertTrue(guard.acquire())
                self.assertIsNotNone(guard.server_fileno)
            finally:
                guard.release()

    def test_reacquire_succeeds_after_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            g1 = SingleInstanceGuard(runtime_dir=tmpdir)
            self.assertTrue(g1.acquire())
            g1.release()

            g2 = SingleInstanceGuard(runtime_dir=tmpdir)
            try:
                self.assertTrue(g2.acquire())
            finally:
                g2.release()


if __name__ == "__main__":
    unittest.main()
