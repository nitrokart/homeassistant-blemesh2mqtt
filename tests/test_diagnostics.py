import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blemesh2mqtt" / "gateway"))

from bluetooth_mesh import models
from bluetooth_mesh.messages.config import ConfigOpcode

from mesh.diagnostics import Diagnostics, LINK_PINGS, LINK_TIMEOUT


class DiagnosticTests(unittest.IsolatedAsyncioTestCase):
    async def test_unanswered_link_probes_stop_sending_after_timeout(self):
        client = object.__new__(models.ConfigClient)
        client.expect_dev = Mock(side_effect=lambda *args, **kwargs: asyncio.get_running_loop().create_future())
        client.send_dev = AsyncMock()
        app = SimpleNamespace(elements=[{models.ConfigClient: client}])
        diagnostics = Diagnostics(app)

        async def skip_probe(report, name, coro):
            coro.close()

        diagnostics._probe = skip_probe
        node = SimpleNamespace(unicast=5, uuid="unreachable")
        with patch("mesh.diagnostics.LINK_TIMEOUT", 0.01):
            report = await diagnostics.run(node)

        sent = client.send_dev.await_count
        await asyncio.sleep(1.05)
        self.assertEqual(report["link"]["received"], 0)
        self.assertEqual(sent, LINK_PINGS)
        self.assertEqual(client.send_dev.await_count, sent)

    async def test_unreachable_node_uses_bounded_single_queries(self):
        client = SimpleNamespace(
            expect_dev=Mock(return_value=object()),
            send_dev=AsyncMock(),
            query=AsyncMock(side_effect=asyncio.TimeoutError),
        )
        app = SimpleNamespace(elements=[{models.ConfigClient: client}])
        diagnostics = Diagnostics(app)
        diagnostics._measure_hops = AsyncMock(side_effect=TimeoutError("no heartbeat"))
        node = SimpleNamespace(unicast=5, uuid="unreachable")

        report = await diagnostics.run(node)

        self.assertFalse(report["reachable"])
        self.assertEqual(report["link"]["sent"], LINK_PINGS)
        self.assertEqual(report["link"]["received"], 0)
        self.assertEqual(client.query.await_count, 6 + LINK_PINGS)
        for call in client.query.await_args_list[-LINK_PINGS:]:
            self.assertEqual(call.kwargs["timeout"], LINK_TIMEOUT)

    async def test_successful_config_response_is_recorded(self):
        def expect_dev(address, *, net_index, opcode, params):
            return opcode

        async def query(request, status, *, timeout):
            await request()
            return {status.name.lower(): {"data": 7}}

        client = SimpleNamespace(expect_dev=expect_dev, send_dev=AsyncMock(), query=query)
        app = SimpleNamespace(elements=[{models.ConfigClient: client}])
        diagnostics = Diagnostics(app)
        diagnostics._measure_hops = AsyncMock(side_effect=TimeoutError("no heartbeat"))
        node = SimpleNamespace(unicast=5, uuid="reachable")

        report = await diagnostics.run(node)

        self.assertTrue(report["reachable"])
        self.assertEqual(report["probes"]["default_ttl"]["value"], {"data": 7})
        self.assertEqual(report["link"]["received"], LINK_PINGS)
        client.send_dev.assert_any_await(
            5, net_index=0, opcode=ConfigOpcode.CONFIG_DEFAULT_TTL_GET, params={}
        )


if __name__ == "__main__":
    unittest.main()
