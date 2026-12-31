"""
Offline unit tests: verify WanEmuClient builds the right HTTP calls (method,
URL, JSON body) without needing a live appliance - these run in every CI
pipeline by default. Tests marked with requires_live_appliance (see
test_smoke_live.py) are the ones that need WANEMU_BASE_URL/USER/PASS.
"""
import errno
import json
import os
import stat
import sys

import pytest

import requests
import responses

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk"))
from wanemu_sdk import WanEmuClient, WanEmuApiError  # noqa: E402
from wanemu_sdk import client as client_module  # noqa: E402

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


def _response_failing_midstream(first_chunk):
    """A 200 response whose body stream breaks after first_chunk, like a
    connection dropped mid-download."""
    import urllib3

    class Raw:
        def stream(self, chunk_size, decode_content=True):
            yield first_chunk
            raise urllib3.exceptions.ProtocolError("Connection broken: IncompleteRead")

        def close(self):
            pass

    resp = requests.Response()
    resp.status_code = 200
    resp.raw = Raw()
    return resp


def _response_ending_short(body, content_length):
    """A 200 response that announces content_length bytes but ends cleanly
    after body - what urllib3 1.26 gives for a connection closed early."""

    class Raw:
        def stream(self, chunk_size, decode_content=True):
            yield body

        def close(self):
            pass

    resp = requests.Response()
    resp.status_code = 200
    resp.headers["Content-Length"] = str(content_length)
    resp.raw = Raw()
    return resp


def test_download_pcap_short_body_raises_and_keeps_existing_file(tmp_path):
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")
    client = _client()
    client._session.get = lambda *a, **k: _response_ending_short(b"\x0a\x0d\x0d\x0a" + b"\0" * 96, 1000)

    try:
        client.download_pcap("abc123", str(out_file))
        assert False, "expected a short download to raise"
    except requests.exceptions.ChunkedEncodingError as e:
        assert "100 of 1000" in str(e)

    assert out_file.read_bytes() == b"previous complete capture"
    assert [p.name for p in tmp_path.iterdir()] == ["capture.pcapng"]


@responses.activate
def test_download_pcap_follows_symlink(tmp_path):
    pcap_bytes = b"\x0a\x0d\x0d\x0a" + b"\x02" * 60
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=pcap_bytes, status=200)
    real = tmp_path / "run42.pcapng"
    real.write_bytes(b"older capture")
    link = tmp_path / "latest.pcapng"
    link.symlink_to("run42.pcapng")

    _client().download_pcap("abc123", str(link))

    assert link.is_symlink()
    assert real.read_bytes() == pcap_bytes


@responses.activate
def test_download_pcap_keeps_file_mode(tmp_path):
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"older capture")
    out_file.chmod(0o640)

    _client().download_pcap("abc123", str(out_file))

    assert stat.S_IMODE(out_file.stat().st_mode) == 0o640


@pytest.mark.skipif(not os.path.exists("/dev/null"), reason="needs /dev/null")
@responses.activate
def test_download_pcap_to_special_file():
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)

    _client().download_pcap("abc123", "/dev/null")


_cannot_lock_folder = os.name != "posix" or os.geteuid() == 0  # root ignores folder permissions


@pytest.mark.skipif(_cannot_lock_folder, reason="needs a non-root POSIX user")
@responses.activate
def test_download_pcap_in_folder_without_create_permission_raises(tmp_path):
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\x03" * 60, status=200)
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")
    tmp_path.chmod(0o555)
    try:
        try:
            _client().download_pcap("abc123", str(out_file))
            assert False, "expected PermissionError"
        except PermissionError as e:
            assert "cannot create a temporary file" in str(e)
        assert out_file.read_bytes() == b"previous complete capture"
        assert [p.name for p in tmp_path.iterdir()] == ["capture.pcapng"]
    finally:
        tmp_path.chmod(0o755)


@pytest.mark.skipif(not os.path.isdir("/dev/fd"), reason="needs /dev/fd")
@responses.activate
def test_download_pcap_to_pipe_via_dev_fd():
    """/dev/stdout or /dev/fd/N on a pipe resolves to a /proc link that
    os.path.exists() calls missing; it must still be written directly."""
    import threading

    pcap_bytes = b"\x0a\x0d\x0d\x0a" + b"\x07" * 100000
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=pcap_bytes, status=200)
    r, w = os.pipe()
    got = []
    reader = threading.Thread(target=lambda: got.append(os.fdopen(r, "rb").read()))
    reader.start()
    try:
        _client().download_pcap("abc123", f"/dev/fd/{w}")
    finally:
        os.close(w)
    reader.join(10)
    assert got == [pcap_bytes]


def test_download_pcap_failure_midstream_keeps_existing_file(tmp_path):
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")
    client = _client()
    client._session.get = lambda *a, **k: _response_failing_midstream(b"\x0a\x0d\x0d\x0a partial")

    try:
        client.download_pcap("abc123", str(out_file))
        assert False, "expected the broken stream to raise"
    except requests.exceptions.ChunkedEncodingError:
        pass

    assert out_file.read_bytes() == b"previous complete capture"
    assert [p.name for p in tmp_path.iterdir()] == ["capture.pcapng"]  # no .part left


def test_download_pcap_failure_midstream_leaves_no_file(tmp_path):
    out_file = tmp_path / "capture.pcapng"
    client = _client()
    client._session.get = lambda *a, **k: _response_failing_midstream(b"\x0a\x0d\x0d\x0a partial")

    try:
        client.download_pcap("abc123", str(out_file))
        assert False, "expected the broken stream to raise"
    except requests.exceptions.ChunkedEncodingError:
        pass

    assert list(tmp_path.iterdir()) == []


@responses.activate
def test_download_pcap_replaces_existing_file_on_success(tmp_path):
    pcap_bytes = b"\x0a\x0d\x0d\x0a" + b"\x01" * 60
    responses.add(
        responses.GET,
        f"{BASE_URL}/API/captures/abc123/pcap",
        body=pcap_bytes,
        status=200,
        content_type="application/octet-stream",
    )
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"older capture")

    _client().download_pcap("abc123", str(out_file))

    assert out_file.read_bytes() == pcap_bytes
    assert [p.name for p in tmp_path.iterdir()] == ["capture.pcapng"]


def test_download_pcap_long_name_and_broken_stream_keeps_existing_file(tmp_path):
    out_file = tmp_path / ("c" * 245 + ".pcapng")  # 252 chars, near the 255 limit
    out_file.write_bytes(b"previous complete capture")
    client = _client()
    client._session.get = lambda *a, **k: _response_failing_midstream(b"\x0a\x0d\x0d\x0a partial")

    try:
        client.download_pcap("abc123", str(out_file))
        assert False, "expected the broken stream to raise"
    except requests.exceptions.ChunkedEncodingError:
        pass

    assert out_file.read_bytes() == b"previous complete capture"
    assert [p.name for p in tmp_path.iterdir()] == [out_file.name]


@responses.activate
def test_download_pcap_long_name_succeeds(tmp_path):
    pcap_bytes = b"\x0a\x0d\x0d\x0a" + b"\x04" * 60
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=pcap_bytes, status=200)
    out_file = tmp_path / ("c" * 245 + ".pcapng")

    _client().download_pcap("abc123", str(out_file))

    assert out_file.read_bytes() == pcap_bytes


@pytest.mark.parametrize("err", [errno.ENOSPC, errno.EROFS, errno.ENAMETOOLONG])
@responses.activate
def test_download_pcap_part_create_error_leaves_output_alone(tmp_path, monkeypatch, err):
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")
    real_open = open

    def fake_open(path, mode="r", *a, **k):
        if str(path).endswith(".part"):
            raise OSError(err, os.strerror(err), str(path))
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr(client_module, "open", fake_open, raising=False)
    try:
        _client().download_pcap("abc123", str(out_file))
        assert False, "expected the create error to be raised"
    except OSError as e:
        assert e.errno == err

    assert out_file.read_bytes() == b"previous complete capture"


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs a non-root POSIX user")
@responses.activate
def test_download_pcap_read_only_file_raises_and_is_left_alone(tmp_path):
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)
    out_file = tmp_path / "reference.pcapng"
    out_file.write_bytes(b"reference capture")
    out_file.chmod(0o444)

    try:
        _client().download_pcap("abc123", str(out_file))
        assert False, "expected PermissionError"
    except PermissionError:
        pass

    assert out_file.read_bytes() == b"reference capture"
    assert [p.name for p in tmp_path.iterdir()] == ["reference.pcapng"]


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs a non-root POSIX user")
@responses.activate
def test_download_pcap_new_file_in_read_only_folder_raises(tmp_path):
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)
    tmp_path.chmod(0o555)
    try:
        try:
            _client().download_pcap("abc123", str(tmp_path / "new.pcapng"))
            assert False, "expected PermissionError"
        except PermissionError:
            pass
        assert list(tmp_path.iterdir()) == []
    finally:
        tmp_path.chmod(0o755)


@responses.activate
def test_download_pcap_rename_refused_raises_and_keeps_file(tmp_path, monkeypatch):
    """Someone else's writable file in a sticky folder like /tmp: the rename
    is refused (EPERM). That is a clear error, and the file is left alone."""
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\x06" * 60, status=200)
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")

    def refuse(src, dst):
        raise PermissionError(errno.EPERM, "Operation not permitted", dst)

    monkeypatch.setattr(os, "replace", refuse)
    try:
        _client().download_pcap("abc123", str(out_file))
        assert False, "expected PermissionError"
    except PermissionError as e:
        assert "cannot replace the output file" in str(e)

    assert out_file.read_bytes() == b"previous complete capture"
    assert [p.name for p in tmp_path.iterdir()] == ["capture.pcapng"]  # .part removed


def _response_with_raw_count(body, content_length, on_wire, encoding):
    class Raw:
        def stream(self, chunk_size, decode_content=True):
            yield body

        def tell(self):
            return on_wire

        def close(self):
            pass

    resp = requests.Response()
    resp.status_code = 200
    resp.headers["Content-Length"] = str(content_length)
    resp.headers["Content-Encoding"] = encoding
    resp.raw = Raw()
    return resp


@pytest.mark.parametrize("encoding", ["identity", "gzip"])
def test_download_pcap_short_encoded_body_raises(tmp_path, encoding):
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")
    client = _client()
    client._session.get = lambda *a, **k: _response_with_raw_count(b"\x0a\x0d\x0d\x0a" + b"\0" * 196, 1000, 100, encoding)

    try:
        client.download_pcap("abc123", str(out_file))
        assert False, "expected a short download to raise"
    except requests.exceptions.ChunkedEncodingError as e:
        assert "100 of 1000" in str(e)
    assert out_file.read_bytes() == b"previous complete capture"


def test_download_pcap_complete_gzip_body_is_accepted(tmp_path):
    # decoded size (200) differs from Content-Length, but all 80 wire bytes arrived
    out_file = tmp_path / "capture.pcapng"
    client = _client()
    client._session.get = lambda *a, **k: _response_with_raw_count(b"\x0a\x0d\x0d\x0a" + b"\0" * 196, 80, 80, "gzip")

    client.download_pcap("abc123", str(out_file))

    assert len(out_file.read_bytes()) == 200


def test_download_pcap_identity_header_without_raw_count(tmp_path):
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"previous complete capture")
    client = _client()
    resp = _response_ending_short(b"\x0a\x0d\x0d\x0a" + b"\0" * 96, 1000)
    resp.headers["Content-Encoding"] = "identity"
    client._session.get = lambda *a, **k: resp

    try:
        client.download_pcap("abc123", str(out_file))
        assert False, "expected a short download to raise"
    except requests.exceptions.ChunkedEncodingError:
        pass
    assert out_file.read_bytes() == b"previous complete capture"


@responses.activate
def test_download_pcap_fsyncs_before_replacing(tmp_path, monkeypatch):
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)
    events = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (events.append("fsync"), real_fsync(fd))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (events.append("replace"), real_replace(a, b))[1])

    _client().download_pcap("abc123", str(tmp_path / "capture.pcapng"))

    assert events == ["fsync", "replace"]


def test_download_pcap_target_deleted_during_download_keeps_download(tmp_path):
    out_file = tmp_path / "capture.pcapng"
    out_file.write_bytes(b"older capture")
    out_file.chmod(0o640)
    first, rest = b"\x0a\x0d\x0d\x0a" + b"\x08" * 40, b"\x08" * 60

    class Raw:
        def stream(self, chunk_size, decode_content=True):
            yield first
            out_file.unlink()  # e.g. a cleanup job, mid-download
            yield rest

        def close(self):
            pass

    resp = requests.Response()
    resp.status_code = 200
    resp.headers["Content-Length"] = str(len(first + rest))
    resp.raw = Raw()
    client = _client()
    client._session.get = lambda *a, **k: resp

    client.download_pcap("abc123", str(out_file))

    assert out_file.read_bytes() == first + rest
    assert stat.S_IMODE(out_file.stat().st_mode) == 0o640  # mode read at the start


@pytest.mark.skipif(not os.path.exists("/dev/null"), reason="needs /dev/null")
@responses.activate
def test_download_pcap_special_file_is_not_fsynced(monkeypatch):
    """Windows' NUL fails fsync with EBADF; other platforms differ again.
    Only regular files are synced, so no platform's error matters."""
    responses.add(responses.GET, f"{BASE_URL}/API/captures/abc123/pcap", body=b"\x0a\x0d\x0d\x0a" + b"\0" * 60, status=200)

    def bad_fsync(fd):
        raise OSError(errno.EBADF, "Bad file descriptor")

    monkeypatch.setattr(os, "fsync", bad_fsync)
    _client().download_pcap("abc123", "/dev/null")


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
