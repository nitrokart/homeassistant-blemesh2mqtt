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


class NodeControlTests(unittest.IsolatedAsyncioTestCase):
    def make_node(self, node_type, client_map):
        node = node_type("test", "light", 5, 1, config=SimpleNamespace(optional=lambda _: None))
        node._app = SimpleNamespace(elements=[client_map], app_keys=[(0, 0)])
        return node

    async def test_onoff_state_updates_only_from_device_status(self):
        client = SimpleNamespace(
            set_onoff_unack=AsyncMock(),
            get_light_status=AsyncMock(return_value={5: {"present_onoff": False}}),
        )
        node = self.make_node(Generic, {models.GenericOnOffClient: client})
        changes = []
        node.subscribe(lambda _node, prop, value: changes.append((prop, value)))

        with self.assertRaisesRegex(TimeoutError, "not confirmed"):
            await node.set_onoff(True)

        client.get_light_status.assert_awaited_once_with([5], 0, timeout=6)
        self.assertEqual(changes, [("onoff", False)])

    async def test_confirmed_onoff_state_is_published(self):
        client = SimpleNamespace(
            set_onoff_unack=AsyncMock(),
            get_light_status=AsyncMock(return_value={5: {"present_onoff": True}}),
        )
        node = self.make_node(Generic, {models.GenericOnOffClient: client})

        await node.set_onoff(True, transition_time=2)

        client.set_onoff_unack.assert_awaited_once_with(5, 0, True, transition_time=2)
        self.assertTrue(node.retained("onoff", False))

    async def test_transition_target_confirms_requested_onoff_state(self):
        client = SimpleNamespace(
            set_onoff_unack=AsyncMock(),
            get_light_status=AsyncMock(
                return_value={5: {"present_onoff": False, "target_onoff": True, "remaining_time": 0.5}}
            ),
        )
        node = self.make_node(Generic, {models.GenericOnOffClient: client})

        await node.set_onoff(True)

        self.assertTrue(node.retained("onoff", False))

    async def test_conflicting_transition_target_is_not_confirmed(self):
        client = SimpleNamespace(
            set_onoff_unack=AsyncMock(),
            get_light_status=AsyncMock(
                return_value={5: {"present_onoff": True, "target_onoff": False, "remaining_time": 0.5}}
            ),
        )
        node = self.make_node(Generic, {models.GenericOnOffClient: client})

        with self.assertRaisesRegex(TimeoutError, "not confirmed"):
            await node.set_onoff(True)

        self.assertTrue(node.retained("onoff", False))

    async def test_home_assistant_transition_is_forwarded_to_mesh(self):
        node = SimpleNamespace(turn_on=AsyncMock(), turn_off=AsyncMock())
        bridge = GenericLightBridge(SimpleNamespace())

        await bridge._mqtt_set(node, {"state": "ON", "transition": 3.2})

        node.turn_on.assert_awaited_once_with(transition_time=3.2)

    async def test_home_assistant_brightness_transition_is_forwarded_to_mesh(self):
        node = SimpleNamespace(set_brightness=AsyncMock(), lightness_from_fraction=lambda value: value)
        bridge = GenericLightBridge(SimpleNamespace())

        await bridge._mqtt_set(node, {"brightness": 255, "transition": 3.2})

        node.set_brightness.assert_awaited_once_with(1, transition_time=3.2)

    async def test_startup_onoff_read_uses_longer_timeout(self):
        client = SimpleNamespace(get_light_status=AsyncMock(return_value={5: {"present_onoff": True}}))
        node = self.make_node(Generic, {models.GenericOnOffClient: client})

        self.assertTrue(await node.get_onoff())

        client.get_light_status.assert_awaited_once_with([5], 0, timeout=6)

    async def test_lightness_reads_wait_for_slow_status_and_publish_zero(self):
        client = SimpleNamespace(get_lightness=AsyncMock(return_value={5: {"present_lightness": 0}}))
        node = self.make_node(Light, {models.LightLightnessClient: client})

        self.assertEqual(await node.get_lightness(), 0)

        client.get_lightness.assert_awaited_once_with([5], 0, timeout=6)
        self.assertEqual(node.retained(Light.BrightnessProperty, None), 0)

    async def test_brightness_uses_confirmed_device_value(self):
        client = SimpleNamespace(
            set_lightness_unack=AsyncMock(),
            get_lightness=AsyncMock(return_value={5: {"present_lightness": 50, "target_lightness": 100}}),
        )
        node = self.make_node(Light, {models.LightLightnessClient: client})

        await node.set_lightness_ack(100, transition_time=3.2)

        client.set_lightness_unack.assert_awaited_once_with(5, 0, 100, transition_time=3.2)
        client.get_lightness.assert_awaited_once_with([5], 0, timeout=6)
        self.assertEqual(node.retained(Light.BrightnessProperty, None), 50)

    async def test_brightness_timeout_does_not_publish_requested_value(self):
        client = SimpleNamespace(
            set_lightness_unack=AsyncMock(),
            get_lightness=AsyncMock(return_value={5: None}),
        )
        node = self.make_node(Light, {models.LightLightnessClient: client})

        with self.assertRaisesRegex(TimeoutError, "did not confirm"):
            await node.set_lightness_ack(100)

        self.assertIsNone(node.retained(Light.BrightnessProperty, None))


if __name__ == "__main__":
    unittest.main()
