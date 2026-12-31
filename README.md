# WAN-Emulator APIs

[![CI](https://github.com/packetronix-etherexpert/WAN-Emulator-APIs/actions/workflows/ci.yml/badge.svg)](https://github.com/packetronix-etherexpert/WAN-Emulator-APIs/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Official REST API reference, Python SDK, and automation examples for the
**Packetronix WAN-Emulator** — an FPGA-based WAN impairment appliance for
testing how applications and networks behave under real-world conditions
like latency, jitter, packet loss, reordering, bandwidth limits, and link
flaps.

This repository lets you drive a WAN-Emulator appliance programmatically
from your own test automation, CI/CD pipelines, or scripts — the same
impairment controls available in the appliance's web UI, exposed as a REST
API.

## What's here

| Directory | Description |
|---|---|
| [`docs/`](docs/api-reference.md) | REST API reference and OpenAPI schema export |
| [`sdk/`](sdk/) | `wanemu-sdk` — a Python client library for the API |
| [`examples/`](examples/) | Runnable scripts showing common tasks |
| [`tests/`](tests/) | pytest suite (offline unit tests + live smoke tests) |
| [`robot/`](robot/) | Robot Framework keyword library and example suite |

Pipeline examples for GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)),
GitLab CI ([`.gitlab-ci.yml`](.gitlab-ci.yml)), and Jenkins ([`Jenkinsfile`](Jenkinsfile))
are included so you can wire impairment testing straight into your existing
CI/CD.

## Requirements

- Python 3.9+
- Network access to a WAN-Emulator appliance
- A valid user account on that appliance (the same credentials used to log
  into its web UI)

## Install

```bash
pip install wanemu-sdk
```

Or, to work from a clone of this repo:

```bash
git clone https://github.com/packetronix-etherexpert/WAN-Emulator-APIs.git
cd WAN-Emulator-APIs
pip install -e sdk/
```

## Quick start

```python
from wanemu_sdk import WanEmuClient

client = WanEmuClient(base_url="https://wanemu.example.com")
client.login(username="admin", password="your-password")

# Impair East.1 (engine 1, direction 1, path 1) with 2% random packet loss
client.set_loss_impairment(
    engine_id=1, dir_id=1, path_id=1,
    Loss_Mode="Random Rate", Loss_BurstSize="1-1",
    Loss_BurstCycle=2.0, Loss_Iterations=0, Loss_Action=True,
)

print(client.get_loss_impairment(engine_id=1, dir_id=1, path_id=1))
```

More complete examples — path filters, path mode, reading and resetting
statistics — are in [`examples/`](examples/).

## Documentation

- [API Reference](docs/api-reference.md) — endpoints grouped by System,
  Path Filter, Path Mode, Impairments, Statistics, Captures, and
  Traffic Generator
- [OpenAPI schema export](docs/openapi/export_openapi.py) — pulls the live,
  auto-generated OpenAPI/Swagger schema directly from your appliance
- [SDK Reference](sdk/README.md) — Python client installation and usage

## Testing against your appliance

The unit test suite mocks all HTTP calls and requires no hardware. To also
run the live smoke tests and Robot Framework suite against a real
appliance, set:

```bash
export WANEMU_BASE_URL=https://wanemu.example.com
export WANEMU_USER=admin
export WANEMU_PASS=your-password

pytest tests/
robot robot/example.robot
```

Without these environment variables set, the live tests are skipped
automatically — this is also how the CI pipelines in this repo behave by
default.

## Authentication

The API uses the same session-based login as the appliance's web UI — there
is currently no separate API key/token. `WanEmuClient.login()` submits your
credentials once and reuses the resulting session for all subsequent calls.

## Scope

This repository covers the impairment, path filter/mode, line rate,
statistics, capture, and traffic generator endpoints currently exposed by
the appliance's REST API. Settings that are configurable only through the
web UI and not yet exposed over REST (for example, port MTU size) are not
included here and will be added once a corresponding API endpoint exists.

## Support

For questions, bug reports, or feature requests, please
[open an issue](https://github.com/packetronix-etherexpert/WAN-Emulator-APIs/issues)
in this repository.

## License

MIT — see [LICENSE](LICENSE).
