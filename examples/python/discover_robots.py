#!/usr/bin/env python3
"""List connected Milly robots by their engraved product ID ("모델명 받아오기").

Run this FIRST on a new setup: it finds the ID stamped on your arm (e.g.
MILLY_ABCD) that every other example passes to create_arm(). It probes the CAN
buses for the ID board and reads the product ID off it — no motor enable or motion command is sent.

  python3 examples/python/discover_robots.py  # Linux / macOS
  python examples/python/discover_robots.py  # Windows
  python3 examples/python/discover_robots.py --interface can0  # Linux / macOS
  python examples/python/discover_robots.py --interface can0  # Windows

Linux scans active CAN interfaces. macOS and Windows default to can0.
Pass --interface to restrict the search to the connected bus.
Ten 100 ms rounds must return the same product ID. A silent initial probe
stops the check early. Follow the CAN setup instructions for your OS first.
"""

from motomind_milly import identity


def main() -> int:
    return identity.main(check_communication=True)


if __name__ == "__main__":
    raise SystemExit(main())
