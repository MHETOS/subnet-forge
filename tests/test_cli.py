"""Tests for the CLI, including requirements-file parsing."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from subnet_forge.cli import main, parse_requirements


def run_cli(argv):
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class TestCli(unittest.TestCase):
    def test_info(self):
        code, out, _ = run_cli(["info", "192.168.1.10/24"])
        self.assertEqual(code, 0)
        self.assertIn("192.168.1.0/24", out)
        self.assertIn("254", out)

    def test_info_json(self):
        code, out, _ = run_cli(["info", "10.0.0.0/30", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["usable_hosts"], 2)

    def test_vlsm_inline_requirements(self):
        code, out, _ = run_cli(
            [
                "vlsm", "192.168.1.0/24",
                "--require", "LAN-A:50",
                "--require", "LAN-B:25",
                "--format", "markdown",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("| LAN-A | 50 | 192.168.1.0/26 |", out)

    def test_vlsm_overflow_exits_2(self):
        code, _, err = run_cli(
            ["vlsm", "192.168.1.0/28", "--require", "BIG:50"]
        )
        self.assertEqual(code, 2)
        self.assertIn("does not fit", err)

    def test_vlsm_without_requirements_exits_2(self):
        code, _, err = run_cli(["vlsm", "192.168.1.0/24"])
        self.assertEqual(code, 2)
        self.assertIn("no requirements", err)

    def test_split_prefix_and_into(self):
        code, out, _ = run_cli(["split", "192.168.1.0/24", "--prefix", "26"])
        self.assertEqual(code, 0)
        self.assertIn("192.168.1.192/26", out)
        code, out, _ = run_cli(["split", "192.168.1.0/24", "--into", "2"])
        self.assertEqual(code, 0)
        self.assertIn("192.168.1.128/25", out)
        code, _, err = run_cli(["split", "192.168.1.0/24", "--into", "3"])
        self.assertEqual(code, 2)
        self.assertIn("power of two", err)

    def test_check_exit_codes(self):
        code, out, _ = run_cli(["check", "192.168.1.0/24", "192.168.1.10"])
        self.assertEqual(code, 0)
        self.assertIn("inside", out)
        code, out, _ = run_cli(["check", "192.168.1.0/24", "10.0.0.5"])
        self.assertEqual(code, 1)
        self.assertIn("outside", out)

    def test_invalid_cidr_exits_2(self):
        code, _, err = run_cli(["info", "999.0.0.0/24"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_output_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "plan.md"
            code, out, _ = run_cli(
                [
                    "vlsm", "192.168.1.0/24",
                    "--require", "LAN-A:50",
                    "--format", "markdown",
                    "--output", str(target),
                ]
            )
            self.assertEqual(code, 0)
            self.assertIn("wrote", out)
            self.assertIn("192.168.1.0/26", target.read_text(encoding="utf-8"))


class TestRequirementFiles(unittest.TestCase):
    def _write(self, tmp: str, name: str, content: str) -> str:
        path = Path(tmp) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_json_list_and_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(
                tmp, "req.json", '[{"name": "LAN-A", "hosts": 50}]'
            )
            self.assertEqual(parse_requirements([], path), [("LAN-A", 50)])
            path = self._write(tmp, "req2.json", '{"LAN-B": 25}')
            self.assertEqual(parse_requirements([], path), [("LAN-B", 25)])

    def test_csv_with_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "req.csv", "name,hosts\nLAN-A,50\nLAN-B,25\n")
            self.assertEqual(
                parse_requirements([], path), [("LAN-A", 50), ("LAN-B", 25)]
            )

    def test_text_with_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(
                tmp, "req.txt", "# campus\nLAN-A 50\nLAN-B:25\n\nWAN = 2\n"
            )
            self.assertEqual(
                parse_requirements([], path),
                [("LAN-A", 50), ("LAN-B", 25), ("WAN", 2)],
            )

    def test_inline_and_file_combine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "req.txt", "LAN-B 25\n")
            self.assertEqual(
                parse_requirements(["LAN-A:50"], path),
                [("LAN-A", 50), ("LAN-B", 25)],
            )

    def test_bad_requirement(self):
        with self.assertRaises(ValueError):
            parse_requirements(["LAN-A:many"], None)
        with self.assertRaises(ValueError):
            parse_requirements(["just-a-name"], None)


if __name__ == "__main__":
    unittest.main()
