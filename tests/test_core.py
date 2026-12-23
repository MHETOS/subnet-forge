"""Tests for CIDR inspection, splitting and containment."""

import unittest

from subnet_forge.core import (
    contains,
    info,
    overlaps,
    parse_network,
    prefix_for_hosts,
    split,
    usable_hosts,
)


class TestInfo(unittest.TestCase):
    def test_ipv4_24(self):
        result = info("192.168.1.0/24")
        self.assertEqual(result.network, "192.168.1.0/24")
        self.assertEqual(result.broadcast_address, "192.168.1.255")
        self.assertEqual(result.netmask, "255.255.255.0")
        self.assertEqual(result.wildcard_mask, "0.0.0.255")
        self.assertEqual(result.total_addresses, 256)
        self.assertEqual(result.usable_hosts, 254)
        self.assertEqual(result.first_usable, "192.168.1.1")
        self.assertEqual(result.last_usable, "192.168.1.254")
        self.assertTrue(result.is_private)
        self.assertEqual(
            result.binary_network, "11000000.10101000.00000001.00000000"
        )

    def test_host_bits_are_normalized(self):
        self.assertEqual(info("192.168.1.10/24").network, "192.168.1.0/24")

    def test_bare_address_is_host_route(self):
        result = info("10.0.0.5")
        self.assertEqual(result.network, "10.0.0.5/32")
        self.assertEqual(result.usable_hosts, 1)
        self.assertEqual(result.first_usable, "10.0.0.5")
        self.assertEqual(result.last_usable, "10.0.0.5")

    def test_point_to_point_31(self):
        result = info("10.0.0.0/31")
        self.assertEqual(result.usable_hosts, 2)
        self.assertEqual(result.first_usable, "10.0.0.0")
        self.assertEqual(result.last_usable, "10.0.0.1")

    def test_ipv6(self):
        result = info("2001:db8::/126")
        self.assertEqual(result.version, 6)
        self.assertIsNone(result.broadcast_address)
        self.assertIsNone(result.wildcard_mask)
        self.assertEqual(result.total_addresses, 4)
        self.assertEqual(result.usable_hosts, 4)  # no broadcast in IPv6
        self.assertEqual(result.last_usable, "2001:db8::3")

    def test_public_address(self):
        result = info("8.8.8.0/24")
        self.assertTrue(result.is_global)
        self.assertFalse(result.is_private)

    def test_invalid_input(self):
        for bad in ("", "192.168.1.0/33", "not-an-ip", "999.0.0.0/24"):
            with self.assertRaises(ValueError, msg=bad):
                parse_network(bad)


class TestUsableAndPrefix(unittest.TestCase):
    def test_usable_hosts(self):
        self.assertEqual(usable_hosts(24), 254)
        self.assertEqual(usable_hosts(30), 2)
        self.assertEqual(usable_hosts(31), 2)
        self.assertEqual(usable_hosts(32), 1)
        self.assertEqual(usable_hosts(126, version=6), 4)
        with self.assertRaises(ValueError):
            usable_hosts(33)

    def test_prefix_for_hosts(self):
        self.assertEqual(prefix_for_hosts(254), 24)
        self.assertEqual(prefix_for_hosts(255), 23)
        self.assertEqual(prefix_for_hosts(50), 26)
        self.assertEqual(prefix_for_hosts(62), 26)
        self.assertEqual(prefix_for_hosts(63), 25)
        self.assertEqual(prefix_for_hosts(2), 30)  # classic sizing
        self.assertEqual(prefix_for_hosts(2, allow_point_to_point=True), 31)
        self.assertEqual(prefix_for_hosts(1), 32)
        with self.assertRaises(ValueError):
            prefix_for_hosts(0)


class TestSplitContainsOverlaps(unittest.TestCase):
    def test_split(self):
        subnets = split("192.168.1.0/24", 26)
        self.assertEqual(
            [s.network for s in subnets],
            [
                "192.168.1.0/26",
                "192.168.1.64/26",
                "192.168.1.128/26",
                "192.168.1.192/26",
            ],
        )
        self.assertTrue(all(s.usable_hosts == 62 for s in subnets))

    def test_split_rejects_bad_prefix(self):
        with self.assertRaises(ValueError):
            split("192.168.1.0/24", 24)
        with self.assertRaises(ValueError):
            split("192.168.1.0/24", 20)
        with self.assertRaises(ValueError):
            split("10.0.0.0/8", 30)  # would create millions of subnets

    def test_contains(self):
        self.assertTrue(contains("192.168.1.0/24", "192.168.1.10"))
        self.assertTrue(contains("192.168.1.0/24", "192.168.1.64/26"))
        self.assertFalse(contains("192.168.1.0/24", "192.168.2.10"))
        self.assertFalse(contains("192.168.1.0/24", "2001:db8::1"))

    def test_overlaps(self):
        self.assertTrue(overlaps("10.0.0.0/24", "10.0.0.128/25"))
        self.assertFalse(overlaps("10.0.0.0/25", "10.0.0.128/25"))
        self.assertFalse(overlaps("10.0.0.0/24", "2001:db8::/32"))


if __name__ == "__main__":
    unittest.main()
