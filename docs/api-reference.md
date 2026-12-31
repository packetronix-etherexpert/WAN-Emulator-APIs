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

## Traffic Generator

Generate traffic or replay pcap/pcapng files out of the emulator ports with
`pxtrafficgen`. Generated and replayed frames are merged onto the port
after the impairments, so they leave the port unimpaired. Capture and the
traffic generator can run at the same time.

A run names an `engine` and a `port` (`1` or `2`). Each engine has its own
Tx channel per port:

| Engine | Port 1 channel | Port 2 channel |
|---|---|---|
| 1 | 0 | 4 |
| 2 | 1 | 5 |
| 3 | 2 | 6 |
| 4 | 3 | 7 |

Only the engines of the current hardware mode exist (see
`/system/mode_info`); a run on any other engine gets a 400. A run is
refused if its port link is down, or if another run is already sending on
that port (409).

### Run spec

The body of `POST /trafficgen/runs`, `/trafficgen/preview` and the
per-port `start` route. Unknown fields get a 422, including the retired
`channel` field (use `engine` and `port`).

| Field | Default | Description |
|---|---|---|
| `mode` | (required) | `generator` (synthetic frames) or `playback` (replay files). |
| `engine` | `1` | Engine to send from, 1 to the current mode's engine count. |
| `port` | `1` | Port `1` or `2` (ignored when `interface_map` is used). |
| `rate` | `max` | `max`, `fixed:R`, `step:A:B:STEP:DWELL`, `ramp:A:B:PERIOD`, `random:MIN:MAX:HOLD`, or `pcap[:SPEED]` (playback at capture timing). Rates take `k`/`M`/`G` and `bps`/`pps`/`%`, e.g. `fixed:5G`, `fixed:50%`. |
| `count` | none | Stop after this many frames. |
| `duration_s` | none | Stop after this many seconds. |
| `line_rate_base` | none | Line rate that `%` rates are relative to, e.g. `10G`. |
| `tx_mode` | `auto` | `auto`, `list` or `single` Tx DMA mode. |
| `fifo_quota` | `64` | 1–512. |
| `pool_mb` | `32` | 0–256. |
| `seed` | none | Seed for random rates and lengths. |
| `dma_store` | `true` | Playback: stream from the DMA frame store. |
| `debug` | `false` | Write Tx DMA wait times to the run's stderr log. |
| `length` | template length | Generator frame lengths: `fixed:N`, `inc:A:B[:STEP]`, `dec:A:B[:STEP]`, `random:A:B`, or `imix`. |
| `template_file` | built-in | Generator: header template, a library file or a Capture tab file. |
| `files` | `[]` | Playback: up to 64 library files (name or path) or Capture tab files (`/tmp/pxcap_<n>.pcap`). |
| `loops` | `1` | Playback passes; `0` = forever (needs `count` or `duration_s`). |
| `interface_map` | none | Playback: pcapng interface id → port `1` or `2` of the engine, to send one file on both ports. |
| `max_gap_s` | none | `pcap` rate: cap idle gaps at this many seconds. |
| `mem_limit_mb` | none | DMA store / RAM preload limit; `0` = read while sending. |

A run's `status` is one of `starting`, `running`, `stopping` (active), or
`completed`, `stopped`, `failed`, `dma_stuck` (finished). While a run is
active, `live` holds its counters (`packets`, `bytes`, `pps`, `elapsed_s`,
…); once finished, `result` holds the final ones.

### Global routes

| Method | Path | Description |
|---|---|---|
| GET | `/trafficgen` | Binary path and whether it is installed, the library folder, the engine count, the ports sending now (`active_ports`: engine, port, channel, run id) and any Tx DMA lock. |
| GET | `/trafficgen/files` | Files playback can use: the library and the Capture tab output. |
| PUT | `/trafficgen/files/{name}` | Upload a pcap or pcapng file to the library. The request body is the file itself (not a multipart form). Add `?overwrite=true` to replace an existing file; otherwise 409. Over the size limit (16 GB by default) gives 413. |
| DELETE | `/trafficgen/files/{name}` | Remove a library file. 409 if an active run uses it. |
| POST | `/trafficgen/preview` | The `pxtrafficgen` command a run spec would run, its channels and any warnings. Nothing is sent. |
| GET | `/trafficgen/runs` | All runs, newest first. |
| POST | `/trafficgen/runs` | Start a run (run spec body). |
| POST | `/trafficgen/runs/batch` | Start 1–8 runs together, all or none, e.g. the same spec with `port` 1 and 2 to send on both ports. The runs share a `group` id. |
| GET | `/trafficgen/runs/{run_id}` | One run, with live counters while it is active. |
| POST | `/trafficgen/runs/{run_id}/stop` | Stop a run (SIGINT, then SIGKILL if it does not exit). `?group=true` also stops the runs started with it. |
| DELETE | `/trafficgen/runs/{run_id}` | Forget a finished run and its logs. 409 if it is still active. |
| POST | `/trafficgen/dma/clear` | Allow runs again after a firmware reload cleared a stuck Tx DMA (`dma_stuck`). |

### Per-engine routes

The same rules, in the `/engine/{engine_id}/...` style of the rest of the
API; `port_id` is `1` or `2`.

| Method | Path | Description |
|---|---|---|
| GET | `/engine/{engine_id}/trafficgen` | Both ports of the engine: channel, link up/down, and the active run, if any. |
| GET | `/engine/{engine_id}/port/{port_id}/trafficgen` | One port. |
| POST | `/engine/{engine_id}/port/{port_id}/trafficgen/start` | Start a run on that port (run spec body). The path sets engine and port; if the body also sets them they must match (400). `interface_map` is refused here (400) – it sends on both ports, so use `POST /trafficgen/runs`. |
| POST | `/engine/{engine_id}/port/{port_id}/trafficgen/stop` | Stop the run sending on that port; `?group=true` also stops the runs started with it. 404 if nothing is sending. |

An engine outside the current mode or a port other than 1 or 2 gives a 400.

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
