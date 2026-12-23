"""VLSM (Variable Length Subnet Masking) allocation.

Given a base network and a list of ``(name, hosts)`` requirements,
allocate one right-sized subnet per requirement:

1. Sort requirements by size, largest first (the classic VLSM rule --
   it keeps blocks aligned and avoids fragmentation).
2. For each, pick the smallest block that fits the host count.
3. Place it at the next free address, aligned to its block size.

The result reports, per subnet, the requested hosts, the usable hosts
the block actually provides, and the waste -- plus overall utilization
of the base network and the space left free. If the requirements do
not fit, :class:`VlsmError` says which requirement overflowed and how
much space was left, instead of silently truncating the plan.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from .core import Network, parse_network, prefix_for_hosts, usable_hosts

__all__ = ["Allocation", "VlsmPlan", "VlsmError", "allocate"]


class VlsmError(ValueError):
    """Raised when requirements cannot be allocated in the base network."""


@dataclass(frozen=True)
class Allocation:
    """One allocated subnet within a VLSM plan."""

    name: str
    requested_hosts: int
    network: str  # CIDR, e.g. "192.168.1.64/27"
    prefix_length: int
    network_address: str
    broadcast_address: str | None  # IPv4 only
    first_usable: str
    last_usable: str
    usable_hosts: int
    total_addresses: int

    @property
    def wasted_hosts(self) -> int:
        """Usable addresses the requirement did not ask for."""
        return self.usable_hosts - self.requested_hosts

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "requested_hosts": self.requested_hosts,
            "network": self.network,
            "prefix_length": self.prefix_length,
            "network_address": self.network_address,
            "broadcast_address": self.broadcast_address,
            "first_usable": self.first_usable,
            "last_usable": self.last_usable,
            "usable_hosts": self.usable_hosts,
            "total_addresses": self.total_addresses,
            "wasted_hosts": self.wasted_hosts,
        }


@dataclass(frozen=True)
class VlsmPlan:
    """A complete VLSM allocation for one base network."""

    base_network: str
    allocations: tuple[Allocation, ...]  # in allocation (size) order
    total_addresses: int
    allocated_addresses: int

    @property
    def free_addresses(self) -> int:
        return self.total_addresses - self.allocated_addresses

    @property
    def utilization_percent(self) -> float:
        if self.total_addresses == 0:
            return 0.0
        return round(100.0 * self.allocated_addresses / self.total_addresses, 2)

    def to_dict(self) -> dict:
        return {
            "base_network": self.base_network,
            "total_addresses": self.total_addresses,
            "allocated_addresses": self.allocated_addresses,
            "free_addresses": self.free_addresses,
            "utilization_percent": self.utilization_percent,
            "allocations": [a.to_dict() for a in self.allocations],
        }


def _validate(requirements: list[tuple[str, int]]) -> None:
    if not requirements:
        raise VlsmError("at least one requirement is needed")
    seen: set[str] = set()
    for name, hosts in requirements:
        if not isinstance(name, str) or not name.strip():
            raise VlsmError("every requirement needs a non-empty name")
        if name in seen:
            raise VlsmError(f"duplicate requirement name: {name!r}")
        seen.add(name)
        if not isinstance(hosts, int) or isinstance(hosts, bool) or hosts < 1:
            raise VlsmError(
                f"requirement {name!r}: hosts must be a positive integer, "
                f"got {hosts!r}"
            )


def allocate(
    base: str,
    requirements: list[tuple[str, int]],
    *,
    allow_point_to_point: bool = False,
) -> VlsmPlan:
    """Allocate VLSM subnets for *requirements* inside *base*.

    >>> plan = allocate("192.168.1.0/24",
    ...                 [("LAN-A", 50), ("LAN-B", 25), ("LAN-C", 10), ("WAN", 2)])
    >>> [(a.name, a.network) for a in plan.allocations]
    [('LAN-A', '192.168.1.0/26'), ('LAN-B', '192.168.1.64/27'), ('LAN-C', '192.168.1.96/28'), ('WAN', '192.168.1.112/30')]
    >>> plan.free_addresses
    140
    """
    _validate(requirements)
    network: Network = parse_network(base)
    version = network.version
    base_start = int(network.network_address)
    base_end = int(network.broadcast_address)

    # Largest first; name as tie-breaker keeps output deterministic.
    ordered = sorted(requirements, key=lambda item: (-item[1], item[0]))

    allocations: list[Allocation] = []
    cursor = base_start
    for name, hosts in ordered:
        prefix = prefix_for_hosts(
            hosts, version, allow_point_to_point=allow_point_to_point
        )
        block_size = 2 ** ((32 if version == 4 else 128) - prefix)
        # Align the start address up to the block boundary.
        start = -(-cursor // block_size) * block_size
        end = start + block_size - 1
        if end > base_end:
            raise VlsmError(
                f"requirement {name!r} ({hosts} hosts, needs a /{prefix} "
                f"block of {block_size} addresses) does not fit in "
                f"{network}: only {max(0, base_end - cursor + 1)} "
                f"addresses remain unallocated"
            )
        subnet = ipaddress.ip_network((start, prefix))
        if version == 4 and prefix <= 30:
            first, last = subnet.network_address + 1, subnet.broadcast_address - 1
        else:
            first, last = subnet.network_address, subnet.broadcast_address
        allocations.append(
            Allocation(
                name=name,
                requested_hosts=hosts,
                network=str(subnet),
                prefix_length=prefix,
                network_address=str(subnet.network_address),
                broadcast_address=(
                    str(subnet.broadcast_address) if version == 4 else None
                ),
                first_usable=str(first),
                last_usable=str(last),
                usable_hosts=usable_hosts(prefix, version),
                total_addresses=block_size,
            )
        )
        cursor = end + 1

    return VlsmPlan(
        base_network=str(network),
        allocations=tuple(allocations),
        total_addresses=network.num_addresses,
        allocated_addresses=sum(a.total_addresses for a in allocations),
    )
