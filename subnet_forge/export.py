"""Render subnet info and VLSM plans as table / JSON / CSV / Markdown.

One column definition per document type drives all four formats, so
the formats can never drift apart. JSON keeps native types (numbers
stay numbers); the text formats stringify the same fields.
"""

from __future__ import annotations

import csv
import io
import json

from .core import SubnetInfo
from .vlsm import VlsmPlan

__all__ = [
    "FORMATS",
    "render_info",
    "render_plan",
    "render_split",
]

FORMATS = ("table", "json", "csv", "markdown")

_PLAN_COLUMNS: tuple[tuple[str, str], ...] = (
    ("name", "Name"),
    ("requested_hosts", "Hosts needed"),
    ("network", "Subnet"),
    ("first_usable", "First usable"),
    ("last_usable", "Last usable"),
    ("broadcast_address", "Broadcast"),
    ("usable_hosts", "Usable"),
    ("wasted_hosts", "Waste"),
)

_SPLIT_COLUMNS: tuple[tuple[str, str], ...] = (
    ("network", "Subnet"),
    ("first_usable", "First usable"),
    ("last_usable", "Last usable"),
    ("broadcast_address", "Broadcast"),
    ("usable_hosts", "Usable hosts"),
)


def _cell(value: object) -> str:
    return "-" if value is None else str(value)


def _render_rows(rows: list[dict], columns, fmt: str) -> str:
    headers = [label for _, label in columns]
    body = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow([key for key, _ in columns])
        writer.writerows(body)
        return buffer.getvalue().rstrip("\n")
    if fmt == "markdown":
        lines = [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
        ]
        lines += ["| " + " | ".join(row) + " |" for row in body]
        return "\n".join(lines)
    # Plain aligned table.
    widths = [
        max(len(headers[i]), *(len(row[i]) for row in body)) if body else len(headers[i])
        for i in range(len(headers))
    ]

    def line(cells: list[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    separator = "  ".join("-" * width for width in widths)
    return "\n".join([line(headers), separator, *(line(row) for row in body)])


def _check_format(fmt: str) -> str:
    fmt = fmt.lower()
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; choose one of {', '.join(FORMATS)}")
    return fmt


def render_info(subnet: SubnetInfo, fmt: str = "table") -> str:
    """Render one subnet's details."""
    fmt = _check_format(fmt)
    data = subnet.to_dict()
    if fmt == "json":
        return json.dumps(data, indent=2)
    labels = [
        ("network", "Network"),
        ("network_address", "Network address"),
        ("broadcast_address", "Broadcast address"),
        ("netmask", "Netmask"),
        ("wildcard_mask", "Wildcard mask"),
        ("prefix_length", "Prefix length"),
        ("total_addresses", "Total addresses"),
        ("usable_hosts", "Usable hosts"),
        ("first_usable", "First usable"),
        ("last_usable", "Last usable"),
        ("binary_network", "Binary network"),
    ]
    rows = [
        {"field": label, "value": _cell(data[key])}
        for key, label in labels
        if data[key] is not None
    ]
    flags = [
        name
        for name in ("private", "global", "loopback", "link_local", "multicast", "reserved")
        if data[f"is_{name}"]
    ]
    rows.append({"field": "Classification", "value": ", ".join(flags) or "regular"})
    if fmt == "csv":
        return _render_rows(rows, (("field", "field"), ("value", "value")), "csv")
    if fmt == "markdown":
        return _render_rows(rows, (("field", "Field"), ("value", "Value")), "markdown")
    width = max(len(row["field"]) for row in rows)
    return "\n".join(f"{row['field'].ljust(width)}  {row['value']}" for row in rows)


def render_plan(plan: VlsmPlan, fmt: str = "table") -> str:
    """Render a VLSM plan, with a summary line in text formats."""
    fmt = _check_format(fmt)
    if fmt == "json":
        return json.dumps(plan.to_dict(), indent=2)
    rows = [allocation.to_dict() for allocation in plan.allocations]
    # Drop the broadcast column entirely for IPv6 plans.
    columns = _PLAN_COLUMNS
    if all(row["broadcast_address"] is None for row in rows):
        columns = tuple(c for c in columns if c[0] != "broadcast_address")
    table = _render_rows(rows, columns, fmt)
    summary = (
        f"Base {plan.base_network}: {plan.allocated_addresses}/"
        f"{plan.total_addresses} addresses allocated "
        f"({plan.utilization_percent:g}%), {plan.free_addresses} free."
    )
    if fmt == "csv":
        return table  # keep CSV machine-clean; summary would break parsers
    if fmt == "markdown":
        return f"{table}\n\n{summary}"
    return f"{table}\n\n{summary}"


def render_split(subnets: list[SubnetInfo], fmt: str = "table") -> str:
    """Render the equal-size subnets produced by ``core.split``."""
    fmt = _check_format(fmt)
    if fmt == "json":
        return json.dumps([s.to_dict() for s in subnets], indent=2)
    rows = [s.to_dict() for s in subnets]
    columns = _SPLIT_COLUMNS
    if rows and all(row["broadcast_address"] is None for row in rows):
        columns = tuple(c for c in columns if c[0] != "broadcast_address")
    return _render_rows(rows, columns, fmt)
