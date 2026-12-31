"""
WanEmuClient - a thin requests-based wrapper over the Packetronix
WAN-Emulator REST API (mounted at /API; see ../../docs/api-reference.md).

Every method name/field matches the corresponding WANFastApi.py route and
its Pydantic request model one-to-one, so there's no separate mapping layer
to keep in sync by hand as the appliance's API evolves - when a field is
renamed server-side, the fix here is a one-line rename, not a redesign.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests


# Sentinel default for upload_trafficgen_file(timeout=...): None is a valid
# requests timeout (wait forever), so it can't mean "use the default".
UPLOAD_TIMEOUT = object()


class WanEmuApiError(RuntimeError):
    """Raised when the appliance returns a non-2xx response."""

    def __init__(self, status_code: int, detail: Any):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"WAN-Emulator API error {status_code}: {detail}")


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
        _request() - that assumes a JSON body, which a binary pcapng isn't."""
        resp = self._session.get(
            f"{self.base_url}/API/captures/{capture_id}/pcap",
            timeout=self.timeout,
            stream=True,
        )
        if not resp.ok:
            try:
                detail = resp.json().get("detail", resp.text)
            except ValueError:
                detail = resp.text
            raise WanEmuApiError(resp.status_code, detail)
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                f.write(chunk)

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
                               timeout: Any = UPLOAD_TIMEOUT) -> dict:
        """Uploads a pcap/pcapng to the library as name. The request body is
        the file itself (not a multipart form), streamed from disk.

        timeout is a requests timeout for this call only. It applies to each
        send and to the wait for the reply, so the client's default (10 s)
        is too short for a multi-GB file to a busy disk. The default,
        (connect, send/read) = (client timeout, 600 s), matches the
        appliance's nginx proxy_send_timeout/proxy_read_timeout for
        uploads. None waits indefinitely."""
        if timeout is UPLOAD_TIMEOUT:
            timeout = (self.timeout, 600.0)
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
