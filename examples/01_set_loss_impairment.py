#!/usr/bin/env python3
"""Logs in, enables 2% random packet loss on East.1, then reads it back."""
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

    client.set_loss_impairment(
        engine_id=1, dir_id=1, path_id=1,
        Loss_Mode="Random Rate",
        Loss_BurstSize="1-1",
        Loss_BurstCycle=2.0,
        Loss_Iterations=0,
        Loss_Action=True,
    )

    settings = client.get_loss_impairment(engine_id=1, dir_id=1, path_id=1)
    print("East.1 Loss settings:", settings)


if __name__ == "__main__":
    main()
