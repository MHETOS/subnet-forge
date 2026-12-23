"""Core subnet mathematics for subnet-forge.

Everything is built on the standard-library :mod:`ipaddress` module;
this file adds the presentation-level facts a network student or
engineer actually asks for (usable range, wildcard mask, binary form,
address classification) and the prefix arithmetic VLSM needs.

Conventions:

* ``info()`` accepts either a network (``192.168.1.0/24``) or a host
  address inside one (``192.168.1.10/24``) and reports on the network.
* IPv4 usable hosts follow the classic rule ``2^(32-prefix) - 2``,
  with the two standard exceptions: a /31 point-to-point link has
  2 usable addresses (RFC 3021) and a /32 host route has 1.
  Block *sizing* for VLSM is classic by default (2 hosts -> /30);
  pass ``allow_point_to_point=True`` to size 2-host blocks as /31.
* IPv6 has no broadcast and no reserved network address, so every
  address in the block counts as usable.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

__all__ = [
    "SubnetInfo",
    "info",
    "parse_network",
    "prefix_for_hosts",
    "usable_hosts",
    "split",
    "contains",
    "overlaps",
]

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def parse_network(value: str) -> Network:
    """Parse ``value`` as a CIDR network, tolerating host bits.

    ``192.168.1.10/24`` parses to the ``192.168.1.0/24`` network.
    A bare address (``192.168.1.10``) is treated as a host route
    (/32 or /128). Raises :class:`ValueError` with a readable message
    for anything else.
    """
    value = value.strip()
    if not value:
        raise ValueError("empty network value")
    try:
        return ipaddress.ip_network(value, strict=False)
    except ValueError as exc:
        raise ValueError(f"invalid CIDR notation: {value!r} ({exc})") from exc


def usable_hosts(prefix_length: int, version: int = 4) -> int:
    """Number of usable host addresses in a block of *prefix_length*."""
    bits = 32 if version == 4 else 128
    if not 0 <= prefix_length <= bits:
        raise ValueError(f"prefix /{prefix_length} is out of range for IPv{version}")
    total = 2 ** (bits - prefix_length)
    if version == 6:
        return total
    if prefix_length == 32:
        return 1
    if prefix_length == 31:
        return 2  # RFC 3021 point-to-point link
    return total - 2


def prefix_for_hosts(
    hosts: int, version: int = 4, *, allow_point_to_point: bool = False
) -> int:
    """Smallest block (largest prefix) that fits *hosts* usable hosts.

    Sizing is classic by default: a 2-host IPv4 block is a /30, keeping
    a network and broadcast address. With ``allow_point_to_point`` it
    becomes a /31 (RFC 3021), which suits router-to-router links.

    >>> prefix_for_hosts(50)
    26
    >>> prefix_for_hosts(2)
    30
    >>> prefix_for_hosts(2, allow_point_to_point=True)
    31
    >>> prefix_for_hosts(1)
    32
    """
    if version == 4 and hosts == 2 and not allow_point_to_point:
        return 30
    if hosts < 1:
        raise ValueError(f"host count must be at least 1, got {hosts}")
    bits = 32 if version == 4 else 128
    for prefix in range(bits, -1, -1):
        if usable_hosts(prefix, version) >= hosts:
            return prefix
    raise ValueError(f"{hosts} hosts do not fit in an IPv{version} address space")


@dataclass(frozen=True)
class SubnetInfo:
    """Everything worth knowing about one subnet."""

    network: str  # "192.168.1.0/24"
    version: int
    prefix_length: int
    network_address: str
    broadcast_address: str | None  # IPv4 only
    netmask: str
    wildcard_mask: str | None  # IPv4 only
    total_addresses: int
    usable_hosts: int
    first_usable: str
    last_usable: str
    is_private: bool
    is_global: bool
    is_loopback: bool
    is_link_local: bool
    is_multicast: bool
    is_reserved: bool
    binary_network: str | None  # dotted binary, IPv4 only

    def to_dict(self) -> dict:
        return {
            "network": self.network,
            "version": self.version,
            "prefix_length": self.prefix_length,
            "network_address": self.network_address,
            "broadcast_address": self.broadcast_address,
            "netmask": self.netmask,
            "wildcard_mask": self.wildcard_mask,
            "total_addresses": self.total_addresses,
            "usable_hosts": self.usable_hosts,
            "first_usable": self.first_usable,
            "last_usable": self.last_usable,
            "is_private": self.is_private,
            "is_global": self.is_global,
            "is_loopback": self.is_loopback,
            "is_link_local": self.is_link_local,
            "is_multicast": self.is_multicast,
            "is_reserved": self.is_reserved,
            "binary_network": self.binary_network,
        }


def _dotted_binary(address: ipaddress.IPv4Address) -> str:
    return ".".join(f"{octet:08b}" for octet in address.packed)


def info(value: str) -> SubnetInfo:
    """Return a :class:`SubnetInfo` for a CIDR value.

    >>> result = info("192.168.1.10/24")
    >>> result.network, result.broadcast_address, result.usable_hosts
    ('192.168.1.0/24', '192.168.1.255', 254)
    >>> result.first_usable, result.last_usable
    ('192.168.1.1', '192.168.1.254')
    """
    network = parse_network(value)
    total = network.num_addresses
    usable = usable_hosts(network.prefixlen, network.version)
    if network.version == 4 and network.prefixlen <= 30:
        first = network.network_address + 1
        last = network.broadcast_address - 1
    else:
        # /31, /32 and all IPv6: the whole block is usable.
        first = network.network_address
        last = network.broadcast_address
    return SubnetInfo(
        network=str(network),
        version=network.version,
        prefix_length=network.prefixlen,
        network_address=str(network.network_address),
        broadcast_address=(
            str(network.broadcast_address) if network.version == 4 else None
        ),
        netmask=str(network.netmask),
        wildcard_mask=(
            str(network.hostmask) if network.version == 4 else None
        ),
        total_addresses=total,
        usable_hosts=usable,
        first_usable=str(first),
        last_usable=str(last),
        is_private=network.is_private,
        is_global=network.is_global,
        is_loopback=network.is_loopback,
        is_link_local=network.is_link_local,
        is_multicast=network.is_multicast,
        is_reserved=network.is_reserved,
        binary_network=(
            _dotted_binary(network.network_address)  # type: ignore[arg-type]
            if network.version == 4
            else None
        ),
    )


def split(value: str, new_prefix: int) -> list[SubnetInfo]:
    """Split a network into equal subnets of *new_prefix* length.

    >>> [s.network for s in split("192.168.1.0/24", 26)]
    ['192.168.1.0/26', '192.168.1.64/26', '192.168.1.128/26', '192.168.1.192/26']
    """
    network = parse_network(value)
    bits = 32 if network.version == 4 else 128
    if not network.prefixlen < new_prefix <= bits:
        raise ValueError(
            f"new prefix /{new_prefix} must be longer than the network's "
            f"/{network.prefixlen} and at most /{bits}"
        )
    count = 2 ** (new_prefix - network.prefixlen)
    if count > 65536:
        raise ValueError(
            f"splitting {network} into /{new_prefix} would create "
            f"{count} subnets; refusing more than 65536"
        )
    return [info(str(subnet)) for subnet in network.subnets(new_prefix=new_prefix)]


def contains(network_value: str, address_value: str) -> bool:
    """True if *address_value* (IP or CIDR) lies inside *network_value*."""
    network = parse_network(network_value)
    try:
        address = ipaddress.ip_address(address_value.strip())
    except ValueError:
        subnet = parse_network(address_value)
        return subnet.version == network.version and subnet.subnet_of(network)
    return address.version == network.version and address in network


def overlaps(first: str, second: str) -> bool:
    """True if the two CIDR blocks share at least one address."""
    a, b = parse_network(first), parse_network(second)
    return a.version == b.version and a.overlaps(b)
