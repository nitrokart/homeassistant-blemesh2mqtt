import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blemesh2mqtt" / "gateway"))

from bluetooth_mesh import models
from mesh.nodes.generic import Generic


class BindingRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def node(self, server, client_type, getter, response, error=asyncio.TimeoutError()):
        node = Generic("test", "light", 6, 1)
        node._composition = SimpleNamespace(element=lambda _: SimpleNamespace(supports=lambda model: model is server))
        config_client = SimpleNamespace(bind_app_key=AsyncMock(side_effect=error))
        model_client = SimpleNamespace(**{getter: AsyncMock(return_value={6: response})})
        node._app = SimpleNamespace(
            elements=[{models.ConfigClient: config_client, client_type: model_client}], app_keys=[(0, 0)]
        )
        return node, model_client

    async def test_timeout_recovers_only_when_model_status_is_received(self):
        cases = (
            (models.GenericOnOffServer, models.GenericOnOffClient, "get_light_status", {"present_onoff": False}),
            (models.LightLightnessServer, models.LightLightnessClient, "get_lightness", {"present_lightness": 50}),
        )
        for server, client_type, getter, response in cases:
            with self.subTest(model=server):
                node, client = self.node(server, client_type, getter, response)
                self.assertTrue(await node.bind_model(server))
                self.assertTrue(node._is_model_bound(server))
                getattr(client, getter).assert_awaited_once_with([6], 0, timeout=3)

    async def test_timeout_does_not_claim_binding_without_status(self):
        for response in (None, {}, {"unrelated": 1}, TimeoutError()):
            with self.subTest(response=response):
                node, _ = self.node(models.GenericOnOffServer, models.GenericOnOffClient, "get_light_status", response)
                with self.assertRaises(asyncio.TimeoutError):
                    await node.bind_model(models.GenericOnOffServer)
                self.assertFalse(node._is_model_bound(models.GenericOnOffServer))

    async def test_binding_errors_other_than_timeout_are_not_hidden(self):
        node, client = self.node(
            models.GenericOnOffServer, models.GenericOnOffClient, "get_light_status", None, ValueError("rejected")
        )
        with self.assertRaisesRegex(ValueError, "rejected"):
            await node.bind_model(models.GenericOnOffServer)
        client.get_light_status.assert_not_awaited()

    async def test_ctl_timeout_is_not_mistaken_for_a_confirmed_binding(self):
        node, client = self.node(
            models.LightCTLServer, models.LightCTLClient, "get_ctl", {"present_ctl_temperature": 3000}
        )
        with self.assertRaises(asyncio.TimeoutError):
            await node.bind_model(models.LightCTLServer)
        client.get_ctl.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
