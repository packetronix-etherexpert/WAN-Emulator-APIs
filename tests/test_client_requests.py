"""
Offline unit tests: verify WanEmuClient builds the right HTTP calls (method,
URL, JSON body) without needing a live appliance - these run in every CI
pipeline by default. Tests marked with requires_live_appliance (see
test_smoke_live.py) are the ones that need WANEMU_BASE_URL/USER/PASS.
"""
import os
import sys

import responses

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk"))
from wanemu_sdk import WanEmuClient, WanEmuApiError  # noqa: E402

BASE_URL = "https://wanemu.test"


@responses.activate
def test_login_posts_credentials_and_sets_session():
    responses.add(responses.POST, f"{BASE_URL}/login", status=200)

    client = WanEmuClient(base_url=BASE_URL)
    client.login("admin", "secret")

    assert len(responses.calls) == 1
    assert responses.calls[0].request.body == "username=admin&password=secret"


@responses.activate
def test_set_loss_impairment_sends_expected_body():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/engine/1/dir/1/impairment/loss/path/1",
        json={"message": "ok"},
        status=200,
    )

    client = WanEmuClient(base_url=BASE_URL)
    client._logged_in = True  # skip login for this unit test
    result = client.set_loss_impairment(
        engine_id=1, dir_id=1, path_id=1,
        Loss_Mode="Random Rate", Loss_BurstSize="1-1",
        Loss_BurstCycle=2.0, Loss_Iterations=0, Loss_Action=True,
    )

    assert result == {"message": "ok"}
    sent_body = responses.calls[0].request.body
    assert b'"Loss_Mode": "Random Rate"' in sent_body or b'"Loss_Mode":"Random Rate"' in sent_body


@responses.activate
def test_start_capture_sends_expected_body():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/captures",
        json={"capture_id": "abc123", "status": "running"},
        status=200,
    )

    client = WanEmuClient(base_url=BASE_URL)
    client._logged_in = True
    result = client.start_capture(engine_id=1, path_id=7, duration_s=30, max_packets=100000)

    assert result == {"capture_id": "abc123", "status": "running"}
    sent_body = responses.calls[0].request.body
    assert b'"path_id": 7' in sent_body or b'"path_id":7' in sent_body


@responses.activate
def test_download_pcap_streams_body_to_file(tmp_path):
    pcap_bytes = b"\x0a\x0d\x0d\x0a" + b"\x00" * 60  # fake pcapng-shaped bytes
    responses.add(
        responses.GET,
        f"{BASE_URL}/API/captures/abc123/pcap",
        body=pcap_bytes,
        status=200,
        content_type="application/octet-stream",
    )

    client = WanEmuClient(base_url=BASE_URL)
    client._logged_in = True
    out_file = tmp_path / "capture.pcapng"
    client.download_pcap("abc123", str(out_file))

    assert out_file.read_bytes() == pcap_bytes


@responses.activate
def test_download_pcap_not_ready_raises_wanemu_api_error():
    responses.add(
        responses.GET,
        f"{BASE_URL}/API/captures/abc123/pcap",
        json={"detail": "Capture is still running"},
        status=409,
    )

    client = WanEmuClient(base_url=BASE_URL)
    client._logged_in = True
    try:
        client.download_pcap("abc123", "/tmp/should-not-be-written.pcapng")
        assert False, "expected WanEmuApiError"
    except WanEmuApiError as e:
        assert e.status_code == 409
        assert "still running" in str(e.detail)


@responses.activate
def test_non_2xx_response_raises_wanemu_api_error():
    responses.add(
        responses.GET,
        f"{BASE_URL}/API/engine/1/dir/1/impairment/loss/path/99",
        json={"detail": "Path ID must be between 1 and 16."},
        status=400,
    )

    client = WanEmuClient(base_url=BASE_URL)
    try:
        client.get_loss_impairment(engine_id=1, dir_id=1, path_id=99)
        assert False, "expected WanEmuApiError"
    except WanEmuApiError as e:
        assert e.status_code == 400
        assert "Path ID" in str(e.detail)
