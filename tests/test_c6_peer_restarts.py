# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import signal
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/test_c6_peer_restarts.py"
spec = importlib.util.spec_from_file_location("peer_restarts", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

FAKE_PEER = """
import signal, sys, time
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
first = int(next(a.split(':=')[1] for a in sys.argv if a.startswith('first_value:=')))
mode = sys.argv[1]
if mode != 'empty':
    for i in range(10):
        value = first + (i if mode != 'duplicate' else 0) - (100 if mode == 'stale' else 0)
        print('state=' + str(value), flush=True)
    if mode != 'no-marker':
        print(f'C6_PEER_READY first={first} count=10 elapsed_ms=1', flush=True)
if mode != 'exit':
    while True:
        time.sleep(1)
"""


class PeerRestartsTest(unittest.TestCase):
    def run_fake(self, mode, stop_signal):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            peer = root / "peer.py"
            peer.write_text(FAKE_PEER)
            return runner.run_peer([sys.executable, "-u", str(peer), mode], 1000,
                                   stop_signal, root / "peer.log", timeout=0.5, settle=0)

    def test_requested_signals(self):
        for stop_signal in (signal.SIGINT, signal.SIGKILL):
            with self.subTest(signal=stop_signal):
                result = self.run_fake("ok", stop_signal)
                self.assertEqual(result["echoes"], 10)
                self.assertEqual(result["exit_code"], 0 if stop_signal == signal.SIGINT else -9)

    def test_empty_log_cannot_pass(self):
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            self.run_fake("empty", signal.SIGKILL)

    def test_duplicate_values_cannot_pass(self):
        with self.assertRaisesRegex(RuntimeError, "ten distinct"):
            self.run_fake("duplicate", signal.SIGKILL)

    def test_self_exiting_peer_is_not_a_kill_test(self):
        with self.assertRaisesRegex(RuntimeError, "peer exited"):
            self.run_fake("exit", signal.SIGKILL)

    def test_previous_connections_values_cannot_pass(self):
        with self.assertRaisesRegex(RuntimeError, "ten distinct"):
            self.run_fake("stale", signal.SIGKILL)

    def test_missing_ready_marker_cannot_pass(self):
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            self.run_fake("no-marker", signal.SIGKILL)


if __name__ == "__main__":
    unittest.main()
