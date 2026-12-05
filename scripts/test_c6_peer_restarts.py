#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Restart the stock ROS peer; keep the board and serial capture running separately."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import time


def run_peer(command, first, stop_signal, log_path, timeout=60, settle=6):
    expected = set(range(first, first + 10))
    ready = re.compile(rf"C6_PEER_READY first={first} count=10 elapsed_ms=\d+")
    started = time.monotonic()
    first_echo_ms = None
    args = [*command, "--ros-args", "-p", f"first_value:={first}",
            "-p", "hold_after_echoes:=true"]
    with log_path.open("x") as log:
        process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            while time.monotonic() - started < timeout:
                # Only consume complete lines. A partially written success marker
                # is not evidence that the peer has finished its exchange.
                contents = log_path.read_text(errors="replace")
                lines = contents.split("\n")[:-1]
                values = [int(line[6:]) for line in lines
                          if re.fullmatch(r"state=\d+", line)]
                if values and first_echo_ms is None:
                    first_echo_ms = round((time.monotonic() - started) * 1000)
                if process.poll() is not None:
                    raise RuntimeError(f"peer exited before the requested signal: {process.returncode}")
                if any(ready.fullmatch(line) for line in lines):
                    if len(values) != 10 or set(values) != expected:
                        raise RuntimeError("ready marker without ten distinct current values")
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("timed out waiting for ten current echoes")
            ten_echoes_ms = round((time.monotonic() - started) * 1000)
            time.sleep(settle)
            if process.poll() is not None:
                raise RuntimeError("peer exited during the observation interval")
            os.killpg(process.pid, stop_signal)
            rc = process.wait(timeout=10)
            expected_rc = 0 if stop_signal == signal.SIGINT else -signal.SIGKILL
            if rc != expected_rc:
                raise RuntimeError(f"peer exit {rc}, expected {expected_rc}")
            return {"first_value": first, "echoes": 10,
                    "first_echo_observed_ms": first_echo_ms,
                    "ten_echoes_observed_ms": ten_echoes_ms, "exit_code": rc}
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=10, help="reconnections after the initial connection")
    parser.add_argument("--signal", choices=("INT", "KILL"), default="KILL")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--settle", type=float, default=6, help="seconds alive after ten echoes")
    parser.add_argument("--gap", type=float, default=8, help="seconds between processes")
    parser.add_argument("--output", type=Path, required=True, help="new directory for raw logs and results")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- /path/to/c6_example_peer")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or not 1 <= args.cycles <= 10000:
        parser.error("supply a peer command and 1..10000 reconnections")
    if not 0 < args.timeout <= 60 or not 0 <= args.settle <= 3600 or not 0 <= args.gap <= 3600:
        parser.error("timeout must be in (0, 60]; settle and gap in [0, 3600] seconds")
    args.output.mkdir(parents=True, exist_ok=False)
    # Disjoint ranges within a run; randomize the run to avoid old queued values.
    first = secrets.randbelow(2**32 - 10 * (args.cycles + 1)) + 1
    stop_signal = getattr(signal, "SIG" + args.signal)
    with (args.output / "cycles.jsonl").open("x") as results:
        for cycle in range(args.cycles + 1):
            row = {"cycle": cycle, "stop_signal": args.signal}
            try:
                row.update(run_peer(command, first + cycle * 10, stop_signal,
                                    args.output / f"peer-{cycle}.log",
                                    args.timeout, args.settle))
                row["status"] = "ok"
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                row.update(status="failed", error=str(error))
            results.write(json.dumps(row) + "\n")
            results.flush()
            print(json.dumps(row), flush=True)
            if row["status"] != "ok":
                return 1
            if cycle != args.cycles:
                time.sleep(args.gap)
    print("Peer exchanges completed. Inspect serial logs separately for reboot, stack and heap behavior.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
