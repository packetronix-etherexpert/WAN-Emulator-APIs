"""
Offline unit tests: verify WanEmuClient builds the right HTTP calls (method,
URL, JSON body) without needing a live appliance - these run in every CI
pipeline by default. Tests marked with requires_live_appliance (see
test_smoke_live.py) are the ones that need WANEMU_BASE_URL/USER/PASS.
"""
import json
import os
import sys

import requests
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


def _client():
    client = WanEmuClient(base_url=BASE_URL)
    client._logged_in = True
    return client


@responses.activate
def test_start_traffic_run_sends_spec_body():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/trafficgen/runs",
        json={"run_id": "r1", "status": "starting", "channels": [4]},
        status=200,
    )

    result = _client().start_traffic_run(mode="generator", engine=1, port=2, rate="fixed:5G", count=1000)

    assert result["run_id"] == "r1"
    body = json.loads(responses.calls[0].request.body)
    assert body == {"mode": "generator", "engine": 1, "port": 2, "rate": "fixed:5G", "count": 1000}


@responses.activate
def test_start_traffic_runs_sends_list_body():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/trafficgen/runs/batch",
        json=[{"run_id": "r1", "group": "g1"}, {"run_id": "r2", "group": "g1"}],
        status=200,
    )

    specs = [{"mode": "generator", "engine": 1, "port": p} for p in (1, 2)]
    result = _client().start_traffic_runs(specs)

    assert [r["group"] for r in result] == ["g1", "g1"]
    assert json.loads(responses.calls[0].request.body) == specs


@responses.activate
def test_stop_traffic_run_group_sets_query_param():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/trafficgen/runs/r1/stop",
        json={"run_id": "r1", "status": "stopping"},
        status=200,
    )

    _client().stop_traffic_run("r1", group=True)

    assert responses.calls[0].request.url.endswith("/API/trafficgen/runs/r1/stop?group=true")


@responses.activate
def test_start_port_traffic_posts_to_engine_port_route():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/engine/1/port/2/trafficgen/start",
        json={"run_id": "r1", "status": "starting", "channels": [4]},
        status=200,
    )

    _client().start_port_traffic(engine_id=1, port_id=2, mode="playback", files=["a.pcapng"], rate="pcap")

    body = json.loads(responses.calls[0].request.body)
    assert body == {"mode": "playback", "files": ["a.pcapng"], "rate": "pcap"}


@responses.activate
def test_stop_port_traffic_nothing_sending_raises_wanemu_api_error():
    responses.add(
        responses.POST,
        f"{BASE_URL}/API/engine/1/port/1/trafficgen/stop",
        json={"detail": "nothing is sending on Engine 1 Port 1"},
        status=404,
    )

    try:
        _client().stop_port_traffic(engine_id=1, port_id=1)
        assert False, "expected WanEmuApiError"
    except WanEmuApiError as e:
        assert e.status_code == 404
        assert "nothing is sending" in str(e.detail)


@responses.activate
def test_upload_trafficgen_file_sends_raw_body(tmp_path):
    pcap_bytes = b"\x0a\x0d\x0d\x0a" + b"\x00" * 60
    src = tmp_path / "in.pcapng"
    src.write_bytes(pcap_bytes)
    sent = {}

    def capture(request):
        # Read the body here, while the SDK still has the file open: older
        # responses versions keep it as the (later closed) file object.
        body = request.body
        sent["body"] = body.read() if hasattr(body, "read") else body
        sent["url"] = request.url
        sent["content_type"] = request.headers["Content-Type"]
        return 200, {}, json.dumps({"file": "my capture.pcapng", "source": "library"})

    responses.add_callback(
        responses.PUT,
        f"{BASE_URL}/API/trafficgen/files/my%20capture.pcapng",
        callback=capture,
        content_type="application/json",
    )

    _client().upload_trafficgen_file("my capture.pcapng", str(src), overwrite=True)

    assert sent["url"].endswith("/API/trafficgen/files/my%20capture.pcapng?overwrite=true")
    assert sent["body"] == pcap_bytes
    assert sent["content_type"] == "application/octet-stream"


def _timeout_seen(client, call):
    seen = []

    def fake_request(method, url, **kwargs):
        seen.append(kwargs.get("timeout", "missing"))
        resp = requests.Response()
        resp.status_code = 200
        resp._content = b"{}"
        return resp

    client._session.request = fake_request
    call()
    return seen[0]


def test_upload_trafficgen_file_timeout(tmp_path):
    src = tmp_path / "in.pcapng"
    src.write_bytes(b"\x0a\x0d\x0d\x0a" + b"\x00" * 60)
    client = WanEmuClient(base_url=BASE_URL, timeout=5.0)

    assert _timeout_seen(client, lambda: client.upload_trafficgen_file("a.pcapng", str(src))) == 600.0
    assert _timeout_seen(client, lambda: client.upload_trafficgen_file("a.pcapng", str(src), timeout=None)) is None
    assert _timeout_seen(client, lambda: client.upload_trafficgen_file("a.pcapng", str(src), timeout=(5, 30))) == (5, 30)
    # other calls keep the client timeout
    assert _timeout_seen(client, client.list_trafficgen_files) == 5.0
