"""
WanEmuClient - a thin requests-based wrapper over the Packetronix
WAN-Emulator REST API (mounted at /API; see ../../docs/api-reference.md).

Every method name/field matches the corresponding WANFastApi.py route and
its Pydantic request model one-to-one, so there's no separate mapping layer
to keep in sync by hand as the appliance's API evolves - when a field is
renamed server-side, the fix here is a one-line rename, not a redesign.
"""
from __future__ import annotations

import errno
import os
import stat
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests


class WanEmuApiError(RuntimeError):
    """Raised when the appliance returns a non-2xx response."""

    def __init__(self, status_code: int, detail: Any):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"WAN-Emulator API error {status_code}: {detail}")


def _write_body(resp: requests.Response, f) -> None:
    """Writes a streamed response body to f, then flushes it to disk. Raises
    ChunkedEncodingError if the bytes that came over the wire don't match the
    server's Content-Length. urllib3 2 already does this; urllib3 1.26
    (allowed by requests>=2.28) ends a cut-off body without an error."""
    received = 0
    for chunk in resp.iter_content(chunk_size=65536):
        f.write(chunk)
        received += len(chunk)
    expected = resp.headers.get("Content-Length", "")
    if expected.isdigit():
        tell = getattr(resp.raw, "tell", None)
        if callable(tell):
            on_wire = tell()  # bytes read off the socket, before any decoding
        elif resp.headers.get("Content-Encoding", "identity").strip().lower() in ("", "identity"):
            on_wire = received
        else:
            on_wire = None  # compressed, and the raw count isn't available
        if on_wire is not None and on_wire != int(expected):
            raise requests.exceptions.ChunkedEncodingError(
                f"download incomplete: {on_wire} of {expected} bytes"
            )
    f.flush()
    # Only a regular file has anything to sync; /dev/null, a pipe or Windows'
    # NUL report fsync errors that differ by platform.
    if stat.S_ISREG(os.fstat(f.fileno()).st_mode):
        os.fsync(f.fileno())


class WanEmuClient:
    def __init__(self, base_url: str, timeout: float = 10.0, verify_tls: bool = True):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._session.verify = verify_tls
        self._logged_in = False

    # -- Session -----------------------------------------------------
    def login(self, username: str, password: str) -> None:
        """Logs in the same way the browser does (session-cookie auth -
        there is no separate API token today, see auth_routes.py)."""
        resp = self._session.post(
            f"{self.base_url}/login",
            data={"username": username, "password": password},
            timeout=self.timeout,
            allow_redirects=True,
        )
        if resp.status_code == 401:
            raise WanEmuApiError(401, "Invalid username or password")
        resp.raise_for_status()
        self._logged_in = True

    def logout(self) -> None:
        self._session.get(f"{self.base_url}/logout", timeout=self.timeout)
        self._logged_in = False

    # -- Low-level request helper -------------------------------------
    def _request(self, method: str, path: str, **kwargs) -> Any:
        kwargs.setdefault("timeout", self.timeout)
        resp = self._session.request(method, f"{self.base_url}/API{path}", **kwargs)
        if not resp.ok:
            try:
                detail = resp.json().get("detail", resp.text)
            except ValueError:
                detail = resp.text
            raise WanEmuApiError(resp.status_code, detail)
        if resp.content:
            return resp.json()
        return None

    def _get(self, path: str) -> Any:
        return self._request("GET", path)

    def _post(self, path: str, body: Any, params: Optional[Dict[str, Any]] = None) -> Any:
        return self._request("POST", path, json=body, params=params)

    def _delete(self, path: str) -> Any:
        return self._request("DELETE", path)

    # -- System ---------------------------------------------------------
    def get_version(self) -> dict:
        return self._get("/system/version")

    def get_mode_info(self) -> dict:
        return self._get("/system/mode_info")

    def get_line_rate(self) -> dict:
        return self._get("/system/line_rate")

    def set_line_rate(self, Rate: str) -> dict:
        return self._post("/system/line_rate", {"Rate": Rate})

    def get_config(self) -> list:
        return self._get("/system/config")

    def get_link_status(self, engine_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/system/link_status")

    # -- Path Filter ------------------------------------------------------
    def set_path_filter(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        """fields: Dst_MAC, Dst_MAC_filter, Dst_IPv46, Dst_Port_Range,
        Src_IPv46, VLAN_Range, Ether_Type, Protocol, Filter_Action."""
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/path_filter/path/{path_id}", fields
        )

    def get_path_filter(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/dir/{dir_id}/path_filter/path/{path_id}")

    def delete_path_filters(self, engine_id: int, dir_id: int) -> dict:
        return self._delete(f"/engine/{engine_id}/dir/{dir_id}/path_filter")

    def delete_path_filter(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/path_filter/delete", {"path_id": path_id}
        )

    # -- Path Mode --------------------------------------------------------
    def set_path_mode(self, engine_id: int, dir_id: int, path_id: int, Mode: str) -> dict:
        """Mode: 'Bypass' | 'Drop' | 'Impair'."""
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/path_mode/path/{path_id}", {"Mode": Mode}
        )

    def get_path_mode(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/dir/{dir_id}/path_mode/path/{path_id}")

    # -- Bandwidth Control (ingress) --------------------------------------
    def set_bandwidth_control(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/bandwidth_control/path/{path_id}",
            fields,
        )

    def get_bandwidth_control(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/bandwidth_control/path/{path_id}"
        )

    # -- Traffic Shaper (egress bandwidth) --------------------------------
    def set_traffic_shaper(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/traffic_shaper/path/{path_id}",
            fields,
        )

    def get_traffic_shaper(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/traffic_shaper/path/{path_id}"
        )

    # -- Latency / Jitter --------------------------------------------------
    def set_latency_jitter(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/latency_jitter/path/{path_id}",
            fields,
        )

    def get_latency_jitter(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/latency_jitter/path/{path_id}"
        )

    # -- Loss ---------------------------------------------------------------
    def set_loss_impairment(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/loss/path/{path_id}", fields
        )

    def get_loss_impairment(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/dir/{dir_id}/impairment/loss/path/{path_id}")

    # -- Misorder (reorder) --------------------------------------------------
    def set_misorder_impairment(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/misorder/path/{path_id}", fields
        )

    def get_misorder_impairment(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/misorder/path/{path_id}"
        )

    # -- Error (corruption) ---------------------------------------------------
    def set_error_impairment(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/error/path/{path_id}", fields
        )

    def get_error_impairment(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/dir/{dir_id}/impairment/error/path/{path_id}")

    # -- Modifier -------------------------------------------------------------
    def set_modifier_impairment(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/modifier/path/{path_id}", fields
        )

    def get_modifier_impairment(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/modifier/path/{path_id}"
        )

    # -- Duplication ------------------------------------------------------------
    def set_duplication_impairment(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/duplication/path/{path_id}", fields
        )

    def get_duplication_impairment(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/duplication/path/{path_id}"
        )

    # -- Link Disconnect (Link Flap) ---------------------------------------------
    def set_link_flap_impairment(self, engine_id: int, dir_id: int, path_id: int, **fields) -> dict:
        return self._post(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/link_disconnect/path/{path_id}",
            fields,
        )

    def get_link_flap_impairment(self, engine_id: int, dir_id: int, path_id: int) -> dict:
        return self._get(
            f"/engine/{engine_id}/dir/{dir_id}/impairment/link_disconnect/path/{path_id}"
        )

    # -- Statistics -----------------------------------------------------------
    def get_statistics(self, port_id: int) -> list:
        return self._get(f"/statistics/{port_id}")

    def reset_statistics(self) -> dict:
        return self._post("/statistics/reset", {})

    def get_metrics_history(self, params: Optional[Dict[str, Any]] = None) -> dict:
        return self._request("GET", "/metrics/history", params=params or {})

    # -- Captures -------------------------------------------------------------
    def list_captures(self) -> list:
        return self._get("/captures")

    def start_capture(self, engine_id: int, path_id: int, duration_s: int, max_packets: int) -> dict:
        return self._post(
            "/captures",
            {
                "engine_id": engine_id,
                "path_id": path_id,
                "duration_s": duration_s,
                "max_packets": max_packets,
            },
        )

    def get_capture(self, capture_id: str) -> dict:
        return self._get(f"/captures/{capture_id}")

    def cancel_capture(self, capture_id: str) -> dict:
        return self._post(f"/captures/{capture_id}/cancel", {})

    def delete_capture(self, capture_id: str) -> dict:
        return self._delete(f"/captures/{capture_id}")

    def get_capture_analysis(self, capture_id: str) -> list:
        return self._get(f"/captures/{capture_id}/analysis")

    def download_pcap(self, capture_id: str, output_path: str) -> None:
        """Streams the capture's raw pcapng to output_path. Bypasses
        _request() - that assumes a JSON body, which a binary pcapng isn't.

        For a regular file (new or existing), the capture goes to a temporary
        .wanemu-*.part file in the same folder, is flushed to disk, and is
        renamed over output_path only once all the bytes the server announced
        have arrived. If the download fails or comes up short, the temporary
        file is removed and output_path is left as it was; a broken or short
        download raises requests.exceptions.ChunkedEncodingError. A symlink
        is followed, and a replaced file keeps its permission bits (but it is
        a new file: other hard links keep the old content, the current user
        owns it, and the old file's group, ACLs, extended attributes and
        SELinux label are not carried over).

        Anything else that exists - /dev/stdout, a pipe, /dev/null - is
        written to directly.

        Raises PermissionError, without downloading, if output_path is a
        write-protected file; and PermissionError if the temporary file can't
        be created or renamed over output_path (e.g. a folder that doesn't
        allow new files, or another user's file in a sticky folder such as
        /tmp). output_path is not changed in any of these cases."""
        try:
            st = os.stat(output_path)  # follows symlinks and /dev/fd, /proc links
        except FileNotFoundError:
            st = None
        regular = st is None or stat.S_ISREG(st.st_mode)
        if regular:
            target = os.path.realpath(output_path)
            if st is not None and not os.access(target, os.W_OK):
                raise PermissionError(errno.EACCES, "output file is not writable", target)

        resp = self._session.get(
            f"{self.base_url}/API/captures/{capture_id}/pcap",
            timeout=self.timeout,
            stream=True,
        )
        with resp:
            if not resp.ok:
                try:
                    detail = resp.json().get("detail", resp.text)
                except ValueError:
                    detail = resp.text
                raise WanEmuApiError(resp.status_code, detail)

            if not regular:
                with open(output_path, "wb") as f:
                    _write_body(resp, f)
                return

            folder = os.path.dirname(target)
            part = os.path.join(folder, f".wanemu-{uuid.uuid4().hex[:12]}.part")
            try:
                part_file = open(part, "xb")
            except PermissionError as e:
                raise PermissionError(
                    e.errno, f"cannot create a temporary file in {folder} for the download", part
                ) from e
            try:
                with part_file:
                    _write_body(resp, part_file)
                if st is not None:
                    # The mode read at the start: output_path may have been
                    # deleted or renamed while the download ran.
                    os.chmod(part, stat.S_IMODE(st.st_mode))
                try:
                    os.replace(part, target)
                except PermissionError as e:
                    raise PermissionError(
                        e.errno, "cannot replace the output file (e.g. another user's file in a sticky folder)", target
                    ) from e
            except BaseException:
                try:
                    os.remove(part)
                except OSError:
                    pass
                raise

    # -- Traffic Generator ----------------------------------------------------
    # Run spec fields (see TrafficRunSpec in trafficgen_routes.py): mode
    # ('generator' | 'playback'), engine, port, rate, count, duration_s,
    # line_rate_base, tx_mode, fifo_quota, pool_mb, seed, dma_store, debug,
    # length, template_file, files, loops, interface_map, max_gap_s,
    # mem_limit_mb. Engine E sends on channel E-1 from Port 1 and E+3 from
    # Port 2.
    def get_trafficgen_info(self) -> dict:
        return self._get("/trafficgen")

    def list_trafficgen_files(self) -> list:
        return self._get("/trafficgen/files")

    def upload_trafficgen_file(self, name: str, file_path: str, overwrite: bool = False,
                               timeout: Any = 600.0) -> dict:
        """Uploads a pcap/pcapng to the library as name. The request body is
        the file itself (not a multipart form), streamed from disk.

        timeout is a requests timeout for this call only; other calls keep
        the client's timeout. requests applies a (connect, read) pair as:
        connect - connecting and each send of the body; read - each wait for
        the reply. A multi-GB upload to a busy disk can stall a send, so the
        client's default (10 s) is too short for both. The default, 600 s
        for both, matches the appliance's nginx proxy_send_timeout and
        proxy_read_timeout for uploads; it also means an unreachable
        appliance takes up to 600 s to fail here. None waits indefinitely."""
        with open(file_path, "rb") as f:
            return self._request(
                "PUT", f"/trafficgen/files/{quote(name, safe='')}",
                data=f, params={"overwrite": "true"} if overwrite else None,
                headers={"Content-Type": "application/octet-stream"},
                timeout=timeout,
            )

    def delete_trafficgen_file(self, name: str) -> dict:
        return self._delete(f"/trafficgen/files/{quote(name, safe='')}")

    def preview_traffic_run(self, **spec) -> dict:
        """The pxtrafficgen command spec would run. Nothing is sent."""
        return self._post("/trafficgen/preview", spec)

    def list_traffic_runs(self) -> list:
        return self._get("/trafficgen/runs")

    def start_traffic_run(self, **spec) -> dict:
        return self._post("/trafficgen/runs", spec)

    def start_traffic_runs(self, specs: List[Dict[str, Any]]) -> list:
        """Starts 1-8 runs together, all or none; they share a group id."""
        return self._post("/trafficgen/runs/batch", specs)

    def get_traffic_run(self, run_id: str) -> dict:
        return self._get(f"/trafficgen/runs/{run_id}")

    def stop_traffic_run(self, run_id: str, group: bool = False) -> dict:
        """group=True also stops the runs started with it."""
        return self._post(f"/trafficgen/runs/{run_id}/stop", {},
                          params={"group": "true"} if group else None)

    def delete_traffic_run(self, run_id: str) -> dict:
        return self._delete(f"/trafficgen/runs/{run_id}")

    def clear_trafficgen_dma_lock(self) -> dict:
        return self._post("/trafficgen/dma/clear", {})

    def get_engine_trafficgen(self, engine_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/trafficgen")

    def get_port_trafficgen(self, engine_id: int, port_id: int) -> dict:
        return self._get(f"/engine/{engine_id}/port/{port_id}/trafficgen")

    def start_port_traffic(self, engine_id: int, port_id: int, **spec) -> dict:
        """Starts a run on this engine's port; the path sets engine and port."""
        return self._post(f"/engine/{engine_id}/port/{port_id}/trafficgen/start", spec)

    def stop_port_traffic(self, engine_id: int, port_id: int, group: bool = False) -> dict:
        return self._post(f"/engine/{engine_id}/port/{port_id}/trafficgen/stop", {},
                          params={"group": "true"} if group else None)
