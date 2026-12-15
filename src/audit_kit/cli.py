"""Command-line entry point: `audit run outputs.csv --rules rules.yaml`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from audit_kit import __version__
from audit_kit.config import ConfigError, load_rules


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="audit", description="Audit AI-generated outputs against control checks.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run all checks and write evidence")
    run.add_argument("outputs", type=Path, help="CSV of AI outputs to audit")
    run.add_argument("--rules", type=Path, required=True, help="rules.yaml")
    run.add_argument("--sources", type=Path, help="directory of source documents (default: <outputs dir>/sources)")
    run.add_argument("--out", type=Path, default=Path("audit_out"), help="evidence output directory")
    run.add_argument("--reviewer", default="", help="reviewer name to pre-fill on the sign-off sheet")
    run.add_argument("--seed", type=int, help="override sampling seed from rules.yaml")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        load_rules(args.rules)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    print("rules loaded")
    return 0
