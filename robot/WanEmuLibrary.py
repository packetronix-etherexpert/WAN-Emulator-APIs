"""
A minimal Robot Framework keyword library over wanemu_sdk.WanEmuClient.

Robot Framework can import any Python class as a library directly, with
each public method becoming a keyword (spaces instead of underscores,
case-insensitive) - so this just exposes the SDK's own method names as
keywords rather than re-implementing anything. See example.robot for usage.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk"))
from wanemu_sdk import WanEmuClient  # noqa: E402


class WanEmuLibrary:
    ROBOT_LIBRARY_SCOPE = "TEST SUITE"

    def __init__(self):
        self._client = None

    def connect_to_wan_emulator(self, base_url, username, password, verify_tls=True):
        self._client = WanEmuClient(base_url=base_url, verify_tls=str(verify_tls).lower() != "false")
        self._client.login(username, password)

    def disconnect_from_wan_emulator(self):
        if self._client:
            self._client.logout()
            self._client = None

    def set_loss_impairment(self, engine_id, dir_id, path_id, **fields):
        return self._client.set_loss_impairment(int(engine_id), int(dir_id), int(path_id), **fields)

    def get_loss_impairment(self, engine_id, dir_id, path_id):
        return self._client.get_loss_impairment(int(engine_id), int(dir_id), int(path_id))

    def set_path_mode(self, engine_id, dir_id, path_id, mode):
        return self._client.set_path_mode(int(engine_id), int(dir_id), int(path_id), Mode=mode)

    def get_path_mode(self, engine_id, dir_id, path_id):
        return self._client.get_path_mode(int(engine_id), int(dir_id), int(path_id))

    def get_statistics(self, port_id):
        return self._client.get_statistics(int(port_id))

    def reset_statistics(self):
        return self._client.reset_statistics()
