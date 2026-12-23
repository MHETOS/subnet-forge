"""subnet-forge: CIDR inspection and VLSM planning, zero dependencies.

Quick start::

    >>> from subnet_forge import info, allocate
    >>> info("192.168.1.10/24").usable_hosts
    254
    >>> plan = allocate("192.168.1.0/24", [("LAN-A", 50), ("LAN-B", 25)])
    >>> [a.network for a in plan.allocations]
    ['192.168.1.0/26', '192.168.1.64/27']
"""

from .core import SubnetInfo, contains, info, overlaps, prefix_for_hosts, split
from .export import render_info, render_plan, render_split
from .vlsm import Allocation, VlsmError, VlsmPlan, allocate

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "SubnetInfo",
    "info",
    "split",
    "contains",
    "overlaps",
    "prefix_for_hosts",
    "Allocation",
    "VlsmPlan",
    "VlsmError",
    "allocate",
    "render_info",
    "render_plan",
    "render_split",
]
