import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blemesh2mqtt" / "gateway"))

from bluetooth_mesh import models
from mesh.nodes.generic import Generic
from mesh.nodes.light import Light
from mqtt.bridges.light import GenericLightBridge


SAMPLE_COMP = {
    "cid": 0x08B4,
    "pid": 8,
    "vid": 3,
    "crpl": 105,
    "features": 7,
    "elements": [
        {
            "location": 0,
            "sig_number": 1,
            "vendor_number": 0,
            "sig_models": [{"model_id": 0x1000}],
            "vendor_models": [],
        }
    ],
}


class CompositionAndLightStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetch_composition_accepts_zero_and_data_keys(self):
        for payload in (
            {"page": 0, "zero": SAMPLE_COMP},
            {"page": 128, "data": SAMPLE_COMP},
            {"page": 130, "data": SAMPLE_COMP},
        ):
            with self.subTest(page=payload["page"]):
                node = Generic("bedroom_lamp", "light", 4, 1)
                config_client = SimpleNamespace(get_composition_data=AsyncMock(return_value={4: payload}))
                nodes_store = SimpleNamespace(persist=lambda: None)
                node._app = SimpleNamespace(
                    elements=[{models.ConfigClient: config_client}],
                    nodes=nodes_store,
                )
                await node.fetch_composition()
                self.assertEqual(node.composition["cid"], 0x08B4)
                self.assertEqual(len(node.composition["elements"]), 1)

    async def test_light_bridge_state_includes_color_mode_for_color_temp(self):
        messenger = SimpleNamespace(publish=AsyncMock())
        bridge = GenericLightBridge(messenger)

        node = Light("bedroom_lamp", "light", 4, 1)
        node.lightness_max = 65535
        node._features.update({Light.OnOffProperty, Light.BrightnessProperty, Light.TemperatureProperty})
        node._retained[Light.OnOffProperty] = True
        node._retained[Light.BrightnessProperty] = 65535
        node._retained[Light.TemperatureProperty] = 4000

        await bridge._state(node, True)
        messenger.publish.assert_awaited_once()
        _, _, suffix, message = messenger.publish.await_args.args
        self.assertEqual(suffix, "state")
        self.assertEqual(message["state"], "ON")
        self.assertEqual(message["color_mode"], "color_temp")
        self.assertEqual(message["color_temp"], 250)


if __name__ == "__main__":
    unittest.main()
