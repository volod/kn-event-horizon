"""Run make targets at the same time when the computer has room, and otherwise one after another.

A target is given as `name=percent`: `PYTEST_SHARE` passes on how much of the computer it may use. Each
target keeps its own test databases on the shared server. The output of a target goes to its own log and is printed when the target
ends. Every started target finishes, and one failure fails the command.
"""

import argparse
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from tests.worker_sizing import SHARE_VARIABLE, WHOLE, can_share, host_resources

LOG_DIRECTORY = Path("test-runs/shared")


def _command(target: str) -> list[str]:
    return ["make", "--no-print-directory", target]


def _share(target: str) -> tuple[str, int]:
    name, _, percent = target.partition("=")
    return name, int(percent)


def one_by_one(targets: Sequence[str]) -> int:
    for target in targets:
        status = subprocess.run(_command(target), check=False).returncode
        if status:
            return status
    return 0


def together(shares: Mapping[str, int], logs: Path) -> int:
    logs.mkdir(parents=True, exist_ok=True)
    running = []
    for target, percent in shares.items():
        # An argument, because one of the outer make would override the environment.
        command = [*_command(target), f"{SHARE_VARIABLE}={percent}"]
        with (logs / f"{target}.log").open("wb") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        running.append((target, process))
    failed = 0
    for target, process in running:
        status = process.wait()
        failed = failed or status
        output = (logs / f"{target}.log").read_text(encoding="utf-8", errors="replace")
        sys.stdout.write(f"== {target}: exit {status}\n{output}")
        sys.stdout.flush()
    return failed


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="run make targets together when memory allows it")
    parser.add_argument("targets", nargs="+")
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    shares = dict(_share(target) for target in args.targets)
    if sum(shares.values()) > WHOLE:
        parser.error(f"the shares add up to more than {WHOLE} percent")
    if can_share(host_resources(), shares.values()):
        sys.stdout.write(f"Running together: {', '.join(args.targets)}.\n")
        sys.stdout.flush()
        return together(shares, args.data_dir / LOG_DIRECTORY)
    sys.stdout.write("Not enough free memory to run together. Running one after another.\n")
    sys.stdout.flush()
    return one_by_one(list(shares))


if __name__ == "__main__":
    raise SystemExit(main())
