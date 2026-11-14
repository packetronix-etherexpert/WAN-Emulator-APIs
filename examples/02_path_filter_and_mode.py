#!/usr/bin/env python3
"""Configures a path filter for East.2 and sets it to Impair mode."""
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

    client.set_path_filter(
        engine_id=1, dir_id=1, path_id=2,
        Dst_MAC="", Dst_MAC_filter="promiscuous",
        Dst_IPv46="10.0.0.0/24", Dst_Port_Range="0-65535",
        Src_IPv46="", VLAN_Range="disable",
        Ether_Type="disable", Protocol="any",
        Filter_Action=True,
    )

    client.set_path_mode(engine_id=1, dir_id=1, path_id=2, Mode="Impair")

    print("Path filter:", client.get_path_filter(engine_id=1, dir_id=1, path_id=2))
    print("Path mode:", client.get_path_mode(engine_id=1, dir_id=1, path_id=2))


if __name__ == "__main__":
    main()
