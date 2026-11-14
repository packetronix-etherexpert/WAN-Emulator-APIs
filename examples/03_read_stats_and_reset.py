#!/usr/bin/env python3
"""Reads per-port statistics, then resets all counters."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk"))
from wanemu_sdk import WanEmuClient  # noqa: E402

BASE_URL = os.environ.get("WANEMU_BASE_URL", "https://localhost")
USERNAME = os.environ.get("WANEMU_USER", "admin")
PASSWORD = os.environ.get("WANEMU_PASS", "")


def main():
    client = WanEmuClient(base_url=BASE_URL, verify_tls=False)
    client.login(USERNAME, PASSWORD)

    port0_stats = client.get_statistics(port_id=0)
    print("Port 0 stream stats:", port0_stats)

    client.reset_statistics()
    print("Statistics reset.")


if __name__ == "__main__":
    main()
