"""Command-line interface for subnet-forge.

Examples (from the repository root, no install needed)::

    python3 -m subnet_forge info 192.168.1.10/24
    python3 -m subnet_forge vlsm 192.168.1.0/24 --require LAN-A:50 --require LAN-B:25
    python3 -m subnet_forge vlsm 10.0.0.0/24 --file examples/requirements.json --format markdown
    python3 -m subnet_forge split 192.168.1.0/24 --prefix 26
    python3 -m subnet_forge check 192.168.1.0/24 192.168.1.10

Exit codes: 0 success (for ``check``: the address is inside),
1 for a negative ``check`` answer, 2 for invalid input.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from .core import contains, info, split
from .export import FORMATS, render_info, render_plan, render_split
from .vlsm import VlsmError, allocate

__all__ = ["build_parser", "main", "parse_requirements"]


def _add_format(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=FORMATS,
        default="table",
        help="output format (default: table)",
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        help="write output to this file instead of stdout",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="subnet-forge",
        description="CIDR inspection, VLSM planning and subnet splitting.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("info", help="show everything about one CIDR block")
    p.add_argument("cidr", help="e.g. 192.168.1.0/24 or 2001:db8::/32")
    _add_format(p)

    p = sub.add_parser("vlsm", help="allocate VLSM subnets from host requirements")
    p.add_argument("base", help="base network, e.g. 192.168.1.0/24")
    p.add_argument(
        "--require",
        action="append",
        default=[],
        metavar="NAME:HOSTS",
        help="one requirement, repeatable (e.g. --require LAN-A:50)",
    )
    p.add_argument(
        "--file",
        metavar="PATH",
        help="requirements file: .json, .csv, or text lines 'NAME HOSTS'",
    )
    p.add_argument(
        "--allow-point-to-point",
        action="store_true",
        help="size 2-host blocks as /31 (RFC 3021) instead of classic /30",
    )
    _add_format(p)

    p = sub.add_parser("split", help="split a network into equal subnets")
    p.add_argument("cidr", help="network to split, e.g. 192.168.1.0/24")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--prefix", type=int, help="new prefix length, e.g. 26")
    group.add_argument(
        "--into",
        type=int,
        metavar="N",
        help="number of equal subnets (must be a power of two)",
    )
    _add_format(p)

    p = sub.add_parser("check", help="is an address/subnet inside a network?")
    p.add_argument("network", help="containing network, e.g. 192.168.1.0/24")
    p.add_argument("address", help="IP address or CIDR to test")

    return parser


def _parse_requirement(text: str) -> tuple[str, int]:
    for separator in (":", "=", ","):
        if separator in text:
            name, _, hosts = text.rpartition(separator)
            break
    else:
        parts = text.rsplit(None, 1)
        if len(parts) != 2:
            raise ValueError(f"cannot parse requirement {text!r}; use NAME:HOSTS")
        name, hosts = parts
    name = name.strip().strip('"').strip("'")
    try:
        return name, int(hosts.strip())
    except ValueError:
        raise ValueError(
            f"requirement {text!r}: host count {hosts.strip()!r} is not a number"
        ) from None


def _requirements_from_json(text: str) -> list[tuple[str, int]]:
    data = json.loads(text)
    if isinstance(data, dict):
        return [(str(name), int(hosts)) for name, hosts in data.items()]
    if isinstance(data, list):
        requirements = []
        for entry in data:
            if not isinstance(entry, dict) or "name" not in entry or "hosts" not in entry:
                raise ValueError(
                    'JSON list entries must look like {"name": "LAN-A", "hosts": 50}'
                )
            requirements.append((str(entry["name"]), int(entry["hosts"])))
        return requirements
    raise ValueError("JSON requirements must be an object or a list of objects")


def _requirements_from_csv(text: str) -> list[tuple[str, int]]:
    requirements = []
    for row in csv.reader(io.StringIO(text)):
        cells = [cell.strip() for cell in row if cell.strip()]
        if not cells or cells[0].lower() == "name":
            continue  # blank line or header
        if len(cells) != 2:
            raise ValueError(f"CSV row {row!r} must have exactly name,hosts")
        requirements.append(_parse_requirement(f"{cells[0]}:{cells[1]}"))
    return requirements


def _requirements_from_text(text: str) -> list[tuple[str, int]]:
    requirements = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            requirements.append(_parse_requirement(line))
    return requirements


def parse_requirements(
    inline: list[str], file_path: str | None
) -> list[tuple[str, int]]:
    """Collect requirements from --require flags and/or a file."""
    requirements = [_parse_requirement(item) for item in inline]
    if file_path:
        path = Path(file_path)
        text = path.read_text(encoding="utf-8")
        suffix = path.suffix.lower()
        if suffix == ".json":
            requirements += _requirements_from_json(text)
        elif suffix == ".csv":
            requirements += _requirements_from_csv(text)
        else:
            requirements += _requirements_from_text(text)
    if not requirements:
        raise ValueError(
            "no requirements given; use --require NAME:HOSTS or --file PATH"
        )
    return requirements


def _emit(text: str, output: str | None) -> int:
    if output:
        Path(output).write_text(text + "\n", encoding="utf-8")
        print(f"wrote {output}")
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "info":
            return _emit(render_info(info(args.cidr), args.format), args.output)
        if args.command == "vlsm":
            requirements = parse_requirements(args.require, args.file)
            plan = allocate(
                args.base,
                requirements,
                allow_point_to_point=args.allow_point_to_point,
            )
            return _emit(render_plan(plan, args.format), args.output)
        if args.command == "split":
            if args.into is not None:
                if args.into < 2 or args.into & (args.into - 1):
                    raise ValueError("--into must be a power of two, at least 2")
                base_prefix = info(args.cidr).prefix_length
                new_prefix = base_prefix + (args.into.bit_length() - 1)
            else:
                new_prefix = args.prefix
            return _emit(
                render_split(split(args.cidr, new_prefix), args.format), args.output
            )
        if args.command == "check":
            inside = contains(args.network, args.address)
            print(
                f"{args.address} is {'inside' if inside else 'outside'} "
                f"{info(args.network).network}"
            )
            return 0 if inside else 1
    except (ValueError, VlsmError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0  # pragma: no cover - argparse enforces a known command


if __name__ == "__main__":
    raise SystemExit(main())
