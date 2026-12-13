# WAN-Emulator REST API Reference

Base URL: `https://<appliance-host>/API` (mounted at `/API` in `app.py`).
All endpoints require an authenticated session — see
[Authentication](../README.md#authentication).

Path parameters used throughout:
- `engine_id` — WAN emulation engine (`1` in single-engine modes).
- `dir_id` — direction/port, `1` = East/Port.1, `2` = West/Port.2.
- `path_id` — 1-indexed path/stream number within that direction.

## System

| Method | Path | Description |
|---|---|---|
| GET | `/system/version` | App version and git commit of the running appliance build. |
| GET | `/system/mode_info` | Current hardware mode, engine count, paths-per-engine, firmware family, and the line rates it supports. |
| GET | `/system/line_rate` | Current port line rate / FEC setting. |
| POST | `/system/line_rate` | Set port line rate / FEC. |
| GET | `/system/config` | Per-port configuration list. |
| GET | `/engine/{engine_id}/system/link_status` | Physical link up/down status. |
| GET | `/debug/global_status` | Raw global status/debug dump. |

## Path Filter

| Method | Path | Description |
|---|---|---|
| POST | `/engine/{engine_id}/dir/{dir_id}/path_filter/path/{path_id}` | Create/update a path's match filter (MAC, IP, VLAN, Ether Type, Protocol, Port Range) and its enable state. |
| GET | `/engine/{engine_id}/dir/{dir_id}/path_filter/path/{path_id}` | Read a path's filter settings. |
| DELETE | `/engine/{engine_id}/dir/{dir_id}/path_filter` | Delete all path filters for a direction. |
| POST | `/engine/{engine_id}/dir/{dir_id}/path_filter/delete` | Delete a single path's filter. |

## Path Mode

| Method | Path | Description |
|---|---|---|
| POST | `/engine/{engine_id}/dir/{dir_id}/path_mode/path/{path_id}` | Set a path's mode: `Bypass`, `Drop`, or `Impair`. |
| GET | `/engine/{engine_id}/dir/{dir_id}/path_mode/path/{path_id}` | Read a path's current mode. |

## Impairments

Each impairment follows the same `POST` (set) / `GET` (read) pair, scoped to
one path:

| Impairment | POST / GET path |
|---|---|
| Bandwidth Control (ingress) | `/engine/{engine_id}/dir/{dir_id}/impairment/bandwidth_control/path/{path_id}` |
| Traffic Shaper (egress bandwidth) | `/engine/{engine_id}/dir/{dir_id}/impairment/traffic_shaper/path/{path_id}` |
| Latency / Jitter | `/engine/{engine_id}/dir/{dir_id}/impairment/latency_jitter/path/{path_id}` |
| Loss | `/engine/{engine_id}/dir/{dir_id}/impairment/loss/path/{path_id}` |
| Misorder (reorder) | `/engine/{engine_id}/dir/{dir_id}/impairment/misorder/path/{path_id}` |
| Error (corruption) | `/engine/{engine_id}/dir/{dir_id}/impairment/error/path/{path_id}` |
| Modifier | `/engine/{engine_id}/dir/{dir_id}/impairment/modifier/path/{path_id}` |
| Duplication | `/engine/{engine_id}/dir/{dir_id}/impairment/duplication/path/{path_id}` |
| Link Disconnect (Link Flap) | `/engine/{engine_id}/dir/{dir_id}/impairment/link_disconnect/path/{path_id}` |

See each Pydantic model in `WANFastApi.py` for the exact request/response
field names (e.g. `LossImpairment`, `MisorderImpairment`) — the SDK in
`../sdk/` mirrors these field names directly.

## Statistics

| Method | Path | Description |
|---|---|---|
| GET | `/statistics/{port_id}` | Per-stream stats for one port (`port_id` = `0` or `1`). |
| POST | `/statistics/reset` | Reset all counters. |
| GET | `/metrics/history` | Historical time-series metrics. |

## Captures

Async packet-capture jobs — start one, poll or list its status, then
fetch the parsed analysis or the raw pcapng once it reaches a terminal
status (`completed`, `failed`, or `cancelled`). Mirrors the shape of
TrafficGen's own Capture Jobs API.

| Method | Path | Description |
|---|---|---|
| GET | `/captures` | List all capture jobs, most recent first. |
| POST | `/captures` | Start a capture (`engine_id`, `path_id`, `duration_s` 1–3600, `max_packets` 1–100000). Returns the new job with status `running`. |
| GET | `/captures/{capture_id}` | Get one job's current status/result. |
| POST | `/captures/{capture_id}/cancel` | Stop a running capture early. Sends the capture process SIGINT for a clean shutdown, so the result looks like a normal completion with fewer packets rather than an error. |
| DELETE | `/captures/{capture_id}` | Delete a finished job and its pcap file. Returns 409 if the job is still running — cancel it first. |
| GET | `/captures/{capture_id}/analysis` | Parsed packet list (`time`, `src`, `dst`, `proto`, `length`, `info`) for a finished job. Returns 409 if still running. |
| GET | `/captures/{capture_id}/pcap` | Download the raw pcapng for a finished job. Returns 404 if no packets were captured or the job was already deleted. |

A job's `status` is one of `running`, `cancelling`, `completed`, `failed`,
`cancelled`.

## Generating the full OpenAPI reference

For the complete, always-accurate schema (every field, type, and
validation rule), export the live OpenAPI document rather than relying on
this hand-written summary:

```bash
python docs/openapi/export_openapi.py --base-url https://<appliance-host>
```

This writes `docs/openapi/openapi.json`, which `docs/openapi/redoc.html`
renders as a browsable reference — publish both via GitHub Pages for a
public, self-updating API reference site.
