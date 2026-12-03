#!/usr/bin/env python3
"""List connected Milly robots by their engraved product ID ("모델명 받아오기").

Run this FIRST on a new setup: it finds the ID stamped on your arm (e.g.
MILLY_ABCD) that every other example passes to create_arm(). It probes the CAN
buses for the ID board and reads the product ID off it — no motor enable or motion command is sent.

  python examples/python/discover_robots.py
  python examples/python/discover_robots.py --interface can0

Follow the CAN setup instructions in the installation guide for your OS first.
"""

from __future__ import annotations

import argparse

import motomind_milly as mm


def main() -> int:
    ap = argparse.ArgumentParser(description="discover Milly robots by product ID")
    ap.add_argument("--interface", action="append", default=None, metavar="canX",
                    help="probe only this interface (repeatable; default: can0)")
    args = ap.parse_args()
    robots = mm.list_robots(args.interface or ["can0"])   # can0 by default; --interface to override
    if not robots:
        print("no robots found — check CAN setup and the ID board power.")
        return 1
    for r in robots:
        print(f"  {r.name or '(no product id programmed)'}  on {r.interface}")
    # use the name with create_arm:  arm = mm.create_arm(robots[0].name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
