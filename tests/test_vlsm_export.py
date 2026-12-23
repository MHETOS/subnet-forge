"""Tests for VLSM allocation and the export formats."""

import csv
import io
import json
import unittest

from subnet_forge.export import render_info, render_plan, render_split
from subnet_forge.core import info, overlaps, split
from subnet_forge.vlsm import VlsmError, allocate

CLASSIC = [("LAN-A", 50), ("LAN-B", 25), ("LAN-C", 10), ("WAN", 2)]


class TestAllocate(unittest.TestCase):
    def test_classic_textbook_example(self):
        plan = allocate("192.168.1.0/24", CLASSIC)
        self.assertEqual(
            [(a.name, a.network) for a in plan.allocations],
            [
                ("LAN-A", "192.168.1.0/26"),
                ("LAN-B", "192.168.1.64/27"),
                ("LAN-C", "192.168.1.96/28"),
                ("WAN", "192.168.1.112/30"),
            ],
        )
        self.assertEqual(plan.allocated_addresses, 116)
        self.assertEqual(plan.free_addresses, 140)
        self.assertEqual(plan.utilization_percent, 45.31)

    def test_input_order_does_not_matter(self):
        shuffled = [("WAN", 2), ("LAN-C", 10), ("LAN-A", 50), ("LAN-B", 25)]
        plan = allocate("192.168.1.0/24", shuffled)
        self.assertEqual(plan.allocations[0].name, "LAN-A")  # largest first
        self.assertEqual(
            {a.name: a.network for a in plan.allocations},
            {a.name: a.network for a in allocate("192.168.1.0/24", CLASSIC).allocations},
        )

    def test_allocations_never_overlap_and_stay_inside(self):
        plan = allocate("10.0.0.0/22", [("A", 500), ("B", 200), ("C", 60), ("D", 12)])
        networks = [a.network for a in plan.allocations]
        for i, first in enumerate(networks):
            for second in networks[i + 1 :]:
                self.assertFalse(overlaps(first, second), (first, second))
        for allocation in plan.allocations:
            self.assertGreaterEqual(allocation.usable_hosts, allocation.requested_hosts)

    def test_waste_reported(self):
        plan = allocate("192.168.1.0/24", [("LAN-A", 50)])
        self.assertEqual(plan.allocations[0].usable_hosts, 62)
        self.assertEqual(plan.allocations[0].wasted_hosts, 12)

    def test_point_to_point_opt_in(self):
        classic = allocate("192.168.1.0/24", [("WAN", 2)])
        self.assertEqual(classic.allocations[0].network, "192.168.1.0/30")
        p2p = allocate(
            "192.168.1.0/24", [("WAN", 2)], allow_point_to_point=True
        )
        self.assertEqual(p2p.allocations[0].network, "192.168.1.0/31")

    def test_ipv6_allocation(self):
        plan = allocate("2001:db8::/120", [("LAN", 100), ("DMZ", 10)])
        self.assertEqual(plan.allocations[0].network, "2001:db8::/121")
        self.assertEqual(plan.allocations[1].network, "2001:db8::80/124")
        self.assertIsNone(plan.allocations[0].broadcast_address)

    def test_overflow_is_a_clear_error(self):
        with self.assertRaises(VlsmError) as ctx:
            allocate("192.168.1.0/28", [("BIG", 50)])
        self.assertIn("BIG", str(ctx.exception))
        self.assertIn("does not fit", str(ctx.exception))

    def test_validation(self):
        with self.assertRaises(VlsmError):
            allocate("192.168.1.0/24", [])
        with self.assertRaises(VlsmError):
            allocate("192.168.1.0/24", [("A", 10), ("A", 5)])
        with self.assertRaises(VlsmError):
            allocate("192.168.1.0/24", [("A", 0)])
        with self.assertRaises(VlsmError):
            allocate("192.168.1.0/24", [("", 10)])
        with self.assertRaises(VlsmError):
            allocate("192.168.1.0/24", [("A", -3)])


class TestExport(unittest.TestCase):
    def setUp(self):
        self.plan = allocate("192.168.1.0/24", CLASSIC)

    def test_table(self):
        text = render_plan(self.plan, "table")
        self.assertIn("LAN-A", text)
        self.assertIn("192.168.1.0/26", text)
        self.assertIn("140 free", text)

    def test_markdown(self):
        text = render_plan(self.plan, "markdown")
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("| Name |"))
        self.assertTrue(lines[1].startswith("| ---"))
        self.assertIn("| WAN | 2 | 192.168.1.112/30 |", text)

    def test_csv_is_machine_clean(self):
        text = render_plan(self.plan, "csv")
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["name"], "LAN-A")
        self.assertEqual(rows[0]["network"], "192.168.1.0/26")
        self.assertNotIn("free", text)  # no summary line in CSV

    def test_json_keeps_native_types(self):
        payload = json.loads(render_plan(self.plan, "json"))
        self.assertEqual(payload["base_network"], "192.168.1.0/24")
        self.assertEqual(payload["free_addresses"], 140)
        self.assertIsInstance(payload["allocations"][0]["usable_hosts"], int)
        self.assertEqual(payload["allocations"][3]["wasted_hosts"], 0)

    def test_info_formats(self):
        subnet = info("192.168.1.0/24")
        self.assertIn("192.168.1.255", render_info(subnet, "table"))
        self.assertIn("| Network | 192.168.1.0/24 |", render_info(subnet, "markdown"))
        payload = json.loads(render_info(subnet, "json"))
        self.assertEqual(payload["usable_hosts"], 254)
        rows = list(csv.reader(io.StringIO(render_info(subnet, "csv"))))
        self.assertEqual(rows[0], ["field", "value"])

    def test_split_formats_and_ipv6_drops_broadcast(self):
        text = render_split(split("2001:db8::/126", 127), "table")
        self.assertNotIn("Broadcast", text)
        payload = json.loads(render_split(split("192.168.1.0/24", 25), "json"))
        self.assertEqual(len(payload), 2)

    def test_unknown_format(self):
        with self.assertRaises(ValueError):
            render_plan(self.plan, "yaml")


if __name__ == "__main__":
    unittest.main()
