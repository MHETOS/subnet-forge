# subnet-forge

**CIDR inspection and VLSM subnet planning from the command line — with table, JSON, CSV and Markdown export, and zero dependencies.**

```console
$ python3 -m subnet_forge vlsm 192.168.1.0/24 --require LAN-A:50 --require LAN-B:25 --require LAN-C:10 --require WAN:2
Name   Hosts needed  Subnet            First usable   Last usable    Broadcast      Usable  Waste
-----  ------------  ----------------  -------------  -------------  -------------  ------  -----
LAN-A  50            192.168.1.0/26    192.168.1.1    192.168.1.62   192.168.1.63   62      12
LAN-B  25            192.168.1.64/27   192.168.1.65   192.168.1.94   192.168.1.95   30      5
LAN-C  10            192.168.1.96/28   192.168.1.97   192.168.1.110  192.168.1.111  14      4
WAN    2             192.168.1.112/30  192.168.1.113  192.168.1.114  192.168.1.115  2       0

Base 192.168.1.0/24: 116/256 addresses allocated (45.31%), 140 free.
```

## Why

Subnetting exercises and real network plans both come down to the same
chores: work out a block's range and usable hosts, carve a base network
into right-sized pieces for each LAN (VLSM), and put the result in a
document or spreadsheet. Doing that by hand is error-prone; doing it in
a web calculator means re-typing everything into your report.
subnet-forge does the maths locally, explains overflow instead of
silently truncating, and exports the plan in the format your report,
spreadsheet or script needs.

## Features

- **`info`** — network/broadcast address, netmask, wildcard mask,
  total and usable hosts, first/last usable, dotted-binary form and
  classification (private, loopback, link-local, ...). Host addresses
  are accepted (`192.168.1.10/24` reports on `192.168.1.0/24`).
- **`vlsm`** — allocate one right-sized subnet per host requirement,
  largest first, with per-subnet waste and overall utilization.
  Requirements come from repeatable `--require NAME:HOSTS` flags or a
  JSON / CSV / text file. Overflow raises a clear error naming the
  requirement that did not fit.
- **`split`** — equal-size subnetting by new prefix (`--prefix 26`) or
  count (`--into 4`), with a guard against creating millions of rows.
- **`check`** — is this address/subnet inside that network? Exit code
  0/1, so it composes in shell scripts.
- **IPv4 and IPv6** — including the /31 point-to-point exception
  (RFC 3021): classic sizing by default (2 hosts → /30), opt in with
  `--allow-point-to-point` for router-to-router /31 links.
- **Export** — `--format table|json|csv|markdown` on every command,
  `--output PATH` to write to a file. CSV stays machine-clean (no
  summary lines); JSON keeps native types.

## Quickstart

No install needed from a clone — run it as a module:

```bash
git clone https://github.com/MHETOS/subnet-forge.git
cd subnet-forge
python3 -m subnet_forge info 192.168.1.10/24
python3 -m subnet_forge vlsm 192.168.1.0/24 --require LAN-A:50 --require LAN-B:25
python3 -m subnet_forge vlsm 192.168.1.0/24 --file examples/requirements.json --format markdown
python3 -m subnet_forge split 192.168.1.0/24 --into 4
python3 -m subnet_forge check 192.168.1.0/24 192.168.1.10
```

Or install it (gives you the `subnet-forge` command):

```bash
pip install .
subnet-forge info 10.0.0.0/8
```

### Example: `info`

```console
$ python3 -m subnet_forge info 192.168.1.10/24
Network            192.168.1.0/24
Network address    192.168.1.0
Broadcast address  192.168.1.255
Netmask            255.255.255.0
Wildcard mask      0.0.0.255
Prefix length      24
Total addresses    256
Usable hosts       254
First usable       192.168.1.1
Last usable        192.168.1.254
Binary network     11000000.10101000.00000001.00000000
Classification     private
```

### Example: Markdown export for a report

```console
$ python3 -m subnet_forge vlsm 192.168.1.0/24 --file examples/requirements.json --format markdown
| Name | Hosts needed | Subnet | First usable | Last usable | Broadcast | Usable | Waste |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LAN-A | 50 | 192.168.1.0/26 | 192.168.1.1 | 192.168.1.62 | 192.168.1.63 | 62 | 12 |
| LAN-B | 25 | 192.168.1.64/27 | 192.168.1.65 | 192.168.1.94 | 192.168.1.95 | 30 | 5 |
| LAN-C | 10 | 192.168.1.96/28 | 192.168.1.97 | 192.168.1.110 | 192.168.1.111 | 14 | 4 |
| WAN | 2 | 192.168.1.112/30 | 192.168.1.113 | 192.168.1.114 | 192.168.1.115 | 2 | 0 |

Base 192.168.1.0/24: 116/256 addresses allocated (45.31%), 140 free.
```

### Requirements files

JSON (list of objects, or a name→hosts object), CSV with a
`name,hosts` header, or plain text lines — see `examples/`:

```text
# campus plan
LAN-A 50
LAN-B:25
WAN = 2
```

### Library use

```python
from subnet_forge import info, allocate, render_plan

info("192.168.1.10/24").usable_hosts        # 254
plan = allocate("192.168.1.0/24", [("LAN-A", 50), ("LAN-B", 25)])
[a.network for a in plan.allocations]       # ['192.168.1.0/26', '192.168.1.64/27']
print(render_plan(plan, "markdown"))
```

## How VLSM allocation works

1. Sort requirements largest-first (the classic rule — it keeps every
   block aligned and avoids fragmentation).
2. Size each block as the smallest prefix whose usable-host count fits
   the requirement (classic IPv4 rule: usable = 2^(32−prefix) − 2).
3. Place blocks consecutively from the base network address.

Allocations are returned in allocation (size) order. If a requirement
does not fit in what remains, you get an error naming it and the space
left — never a partial plan.

## Project layout

```
subnet_forge/
  core.py     CIDR parsing, subnet info, split/contains/overlaps
  vlsm.py     VLSM allocation + plan model
  export.py   table / JSON / CSV / Markdown rendering
  cli.py      argparse CLI (python3 -m subnet_forge)
tests/        unittest suite (42 tests)
examples/     sample requirements files (JSON + CSV)
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

42 tests, standard library only: the textbook VLSM example, alignment
and non-overlap properties, IPv6, /31 handling, overflow and validation
errors, all four export formats, and CLI exit codes.

## Tech

- Python ≥ 3.10, **standard library only** (built on `ipaddress`)
- `unittest` test suite, `argparse` CLI, `pyproject.toml` packaging

## Roadmap

- [ ] Summarize a list of CIDRs into the smallest covering set (route aggregation)
- [ ] Report the largest free block remaining after a VLSM plan
- [ ] Interactive mode for building a plan step by step
- [ ] Publish to PyPI

## License

MIT — see [LICENSE](LICENSE). © 2026 WAHBI Mohamed Amine.
