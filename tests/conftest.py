import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk"))
from wanemu_sdk import WanEmuClient  # noqa: E402

WANEMU_BASE_URL = os.environ.get("WANEMU_BASE_URL")
WANEMU_USER = os.environ.get("WANEMU_USER")
WANEMU_PASS = os.environ.get("WANEMU_PASS")

requires_live_appliance = pytest.mark.skipif(
    not WANEMU_BASE_URL,
    reason="WANEMU_BASE_URL not set - skipping tests that need a live appliance",
)


@pytest.fixture
def live_client():
    client = WanEmuClient(base_url=WANEMU_BASE_URL, verify_tls=False)
    client.login(WANEMU_USER, WANEMU_PASS)
    yield client
    client.logout()
