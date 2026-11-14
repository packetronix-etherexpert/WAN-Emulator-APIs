"""
Smoke tests against a real, reachable appliance. Skipped automatically
unless WANEMU_BASE_URL (+ WANEMU_USER/WANEMU_PASS) are set in the
environment - wire those up as CI secrets for a nightly/staging run against
real hardware, and leave them unset for the default per-commit pipeline.
"""
from conftest import requires_live_appliance


@requires_live_appliance
def test_mode_info_reachable(live_client):
    info = live_client.get_mode_info()
    assert "mode_id" in info


@requires_live_appliance
def test_set_and_read_back_loss_impairment(live_client):
    live_client.set_loss_impairment(
        engine_id=1, dir_id=1, path_id=1,
        Loss_Mode="Random Rate", Loss_BurstSize="1-1",
        Loss_BurstCycle=1.0, Loss_Iterations=0, Loss_Action=True,
    )
    settings = live_client.get_loss_impairment(engine_id=1, dir_id=1, path_id=1)
    assert settings["Loss_Action"] is True
    assert settings["Loss_Mode"] == "Random Rate"

    # Clean up - leave the path disabled after the test.
    live_client.set_loss_impairment(
        engine_id=1, dir_id=1, path_id=1,
        Loss_Mode="Random Rate", Loss_BurstSize="1-1",
        Loss_BurstCycle=1.0, Loss_Iterations=0, Loss_Action=False,
    )
