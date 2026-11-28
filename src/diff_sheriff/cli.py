"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from . import __version__
from .core import collect_diff, parse_diff, render_markdown, render_text


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="diff-sheriff",
        description="Get a local, explainable risk summary of your Git changes.",
        epilog="Examples: diff-sheriff | diff-sheriff --staged | diff-sheriff --base origin/main --format json",
    )
    parser.add_argument("--base", help="Compare committed changes since a base ref (for example origin/main)")
    parser.add_argument("--staged", action="store_true", help="Analyze the Git index instead of unstaged changes")
    parser.add_argument("--format", choices=("text", "markdown", "json"), default="text", help="Output format")
    parser.add_argument("--fail-on", type=int, metavar="SCORE", help="Exit with status 1 when risk reaches SCORE (0–100)")
    parser.add_argument("--version", action="version", version=f"diff-sheriff {__version__}")
    args = parser.parse_args()
    if args.base and args.staged:
        parser.error("--base and --staged cannot be used together")
    if args.fail_on is not None and not 0 <= args.fail_on <= 100:
        parser.error("--fail-on must be between 0 and 100")
    try:
        diff, warnings = collect_diff(base=args.base, staged=args.staged)
        if args.base:
            status = subprocess.run(["git", "status", "--short"], capture_output=True, text=True)
            if status.stdout.strip():
                warnings.append("--base compares committed refs; uncommitted working tree changes are excluded.")
        report = parse_diff(diff, warnings=warnings, base=args.base)
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"diff-sheriff: {exc}", file=sys.stderr)
        raise SystemExit(2)
    if args.format == "json":
        print(json.dumps(report.to_dict(), indent=2))
    elif args.format == "markdown":
        print(render_markdown(report))
    else:
        print(render_text(report))
    if args.fail_on is not None and report.score >= args.fail_on:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
