"""Command-line entry point: `audit run outputs.csv --rules rules.yaml`."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from audit_kit import __version__
from audit_kit.config import ConfigError, load_rules
from audit_kit.inputs import InputError, load_outputs, sha256_file
from audit_kit.report.evidence import write_evidence
from audit_kit.report.signoff import write_signoff
from audit_kit.runner import AuditRun, run_audit, summarize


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


def _metadata(args: argparse.Namespace, seed: int, sources_dir: Path) -> dict:
    now = datetime.now(timezone.utc)
    outputs_sha = sha256_file(args.outputs)
    return {
        "run_id": f"{now:%Y%m%dT%H%M%SZ}-{outputs_sha[:8]}",
        "generated_at_utc": now.isoformat(timespec="seconds"),
        "tool_version": __version__,
        "inputs": {
            "outputs": {"path": args.outputs.as_posix(), "sha256": outputs_sha},
            "rules": {"path": args.rules.as_posix(), "sha256": sha256_file(args.rules)},
            "sources_dir": sources_dir.as_posix(),
        },
        "sampling_seed": seed,
        "reviewer": args.reviewer,
    }


def _print_summary(run: AuditRun, paths: list[Path]) -> None:
    summary = summarize(run)
    print(f"Audited {summary['records']} records.")
    for check_id, c in summary["checks"].items():
        print(f"  {check_id} {c['name']:<18} pass {c['PASS']:>3}  fail {c['FAIL']:>3}  not tested {c['NOT_TESTED']:>3}")
    print(f"  C5 Review sampling     {summary['selected_for_review']} selected "
          f"({summary['records_with_exceptions']} exceptions + random sample)")
    for path in paths:
        print(f"Wrote {path.as_posix()}")


def run_command(args: argparse.Namespace) -> int:
    rules = load_rules(args.rules)
    if args.seed is not None:
        rules = replace(rules, sampling=replace(rules.sampling, seed=args.seed))
    records = load_outputs(args.outputs)
    sources_dir = args.sources or args.outputs.parent / "sources"
    if not sources_dir.is_dir():
        raise InputError(f"sources directory not found: {sources_dir}")

    run = run_audit(records, rules, sources_dir)
    metadata = _metadata(args, rules.sampling.seed, sources_dir)
    csv_path, json_path = write_evidence(run, metadata, args.out)
    html_path = write_signoff(run, metadata, args.out)
    _print_summary(run, [csv_path, json_path, html_path])
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run_command(args)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
    except InputError as exc:
        print(f"input error: {exc}", file=sys.stderr)
    return 2
