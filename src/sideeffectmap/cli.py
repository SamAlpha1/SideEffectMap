"""Command-line interface for SideEffectMap."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .core import DEFAULT_EXCLUDES, run_and_measure


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sideeffectmap", description="Run a command and map its filesystem side effects.")
    parser.add_argument("--version", action="version", version="sideeffectmap 0.1.0")
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run", help="snapshot, run, snapshot again, and diff")
    run.add_argument("--root", default=".")
    run.add_argument("--timeout", type=float, default=60.0)
    run.add_argument("--exclude", action="append", default=[])
    run.add_argument("--output")
    run.add_argument("--fail-on-change", action="store_true")
    run.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        report = run_and_measure(
            args.root,
            command,
            excludes=(*DEFAULT_EXCLUDES, *args.exclude),
            timeout=args.timeout,
        )
        rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        changed = sum(report["summary"].values()) > 0
        if args.fail_on_change and changed:
            return 10
        return int(report["exit_code"])
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

