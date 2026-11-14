# wanemu-sdk

Python SDK for the Packetronix WAN-Emulator REST API. Thin `requests`
wrapper over the endpoints documented in [`../docs/api-reference.md`](../docs/api-reference.md) -
one method per endpoint, field names matching the appliance's own Pydantic
models exactly so there's no translation layer to keep in sync by hand.

## Install

```bash
pip install -e sdk/   # from this bundle, during development
# or, once published to PyPI/an internal index:
pip install wanemu-sdk
```

## Quick start

```python
from wanemu_sdk import WanEmuClient

client = WanEmuClient(base_url="https://wanemu.example.com")
client.login(username="admin", password="***")

# Enable 2% random loss on East.1 (engine 1, dir 1, path 1)
client.set_loss_impairment(
    engine_id=1, dir_id=1, path_id=1,
    Loss_Mode="Random Rate", Loss_BurstSize="1-1",
    Loss_BurstCycle=2.0, Loss_Iterations=0, Loss_Action=True,
)

print(client.get_loss_impairment(engine_id=1, dir_id=1, path_id=1))
```
