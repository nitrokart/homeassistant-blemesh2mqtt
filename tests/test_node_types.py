import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blemesh2mqtt" / "gateway"))

from aiohttp.test_utils import TestClient, TestServer
from bluetooth_mesh import models

from gateway import MqttGateway, NODE_TYPES
from mesh import NodeManager
from modules.provisioner import ProvisionerModule
from tools import Config, Store
from web import WebServer


UUID_VALUE = UUID("12345678-1234-5678-1234-567812345678")


class NodeTypeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        path = Path(self.directory.name)
        self.config = Config(filename=path / "config.yaml")
        self.store = Store(location=path / "nodes.yaml")

    def manager(self):
        return NodeManager(self.store, self.config, NODE_TYPES)

    def set_config(self, node_type):
        self.config.set_node("plug", {"uuid": str(UUID_VALUE), "type": node_type})

    async def test_onboarded_type_survives_reconfigure_and_restart(self):
        for selected, other in (("light", "switch"), ("switch", "light")):
            with self.subTest(selected=selected):
                self.store.reset()
                self.set_config(selected)
                nodes = self.manager()
                provisioner = ProvisionerModule()
                provisioner.app = SimpleNamespace(nodes=nodes)
                provisioner._add_node_complete(UUID_VALUE.bytes, 4, 1)
                node = nodes.get(UUID_VALUE)
                self.assertEqual(node.type, selected)
                self.assertIsInstance(node, NODE_TYPES[selected])

                self.set_config(other)
                node = nodes.rebuild(UUID_VALUE)
                self.assertEqual(node.type, selected)
                self.assertIsInstance(node, NODE_TYPES[selected])
                client = SimpleNamespace(add_app_key=AsyncMock(), set_relay=AsyncMock())
                provisioner.app = SimpleNamespace(
                    nodes=nodes, elements=[{models.ConfigClient: client}], app_keys=[(0, 0, b"key")]
                )
                await provisioner._configure(node)
                self.assertEqual(node.type, selected)
                self.assertEqual(self.manager().get(UUID_VALUE).type, selected)
                self.assertIsInstance(self.manager().get(UUID_VALUE), NODE_TYPES[selected])

    async def test_reprovision_cannot_overwrite_existing_type(self):
        for selected, other in (("light", "switch"), ("switch", "light")):
            with self.subTest(selected=selected):
                node = SimpleNamespace(type=selected)
                config = SimpleNamespace(set_node=Mock())
                app = SimpleNamespace(_nodes=SimpleNamespace(get=Mock(return_value=node)), _config=config)
                with self.assertRaisesRegex(ValueError, "fixed at onboarding"):
                    await MqttGateway.provision(app, UUID_VALUE, "plug", {"type": other})
                config.set_node.assert_not_called()

    async def test_power_does_not_promote_generic_node(self):
        app = SimpleNamespace(_nodes=SimpleNamespace(get=Mock(return_value=SimpleNamespace(type="generic"))))
        with self.assertRaisesRegex(ValueError, "cannot be switched"):
            await MqttGateway.set_power(app, UUID_VALUE, True)

    async def test_type_change_endpoint_is_unavailable(self):
        server = WebServer(SimpleNamespace(), None, NODE_TYPES)
        async with TestClient(TestServer(server._web)) as client:
            response = await client.post(f"/api/nodes/{UUID_VALUE}/type", json={"type": "switch"})
            self.assertEqual(response.status, 404)


if __name__ == "__main__":
    unittest.main()
