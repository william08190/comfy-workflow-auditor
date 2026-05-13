"""Command-line interface for comfy-workflow-auditor."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .auditor import audit_workflow, diff_reports, format_markdown


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "audit":
            workflow = read_json(args.workflow)
            report = audit_workflow(workflow, source=str(args.workflow))
        elif args.command == "diff":
            left = audit_workflow(read_json(args.left), source=str(args.left))
            right = audit_workflow(read_json(args.right), source=str(args.right))
            report = diff_reports(left, right)
        else:
            parser.print_help()
            return 2

        output = render_report(report, args.format)
        if args.output:
            args.output.write_text(output, encoding="utf-8")
        else:
            print(output)
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"comfy-audit: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="comfy-audit",
        description="Audit ComfyUI workflow JSON for portability risks.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    audit = subparsers.add_parser("audit", help="audit one workflow JSON file")
    audit.add_argument("workflow", type=Path)
    add_output_flags(audit)

    diff = subparsers.add_parser("diff", help="compare two workflow JSON files")
    diff.add_argument("left", type=Path)
    diff.add_argument("right", type=Path)
    add_output_flags(diff)
    return parser


def add_output_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="output format",
    )
    parser.add_argument("-o", "--output", type=Path, help="write report to a file")


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def render_report(report: dict[str, Any], output_format: str) -> str:
    if output_format == "json":
        return json.dumps(report, indent=2, sort_keys=True) + "\n"
    return format_markdown(report)


if __name__ == "__main__":
    raise SystemExit(main())
