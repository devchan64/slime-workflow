"""Explicit opt-in only: connects to the user-managed gateway."""
import os
import unittest

from workflow.tests import test_hermes_readonly_mcp


class LiveGatewayTests(unittest.TestCase):
    _check_isolated_mcp = test_hermes_readonly_mcp.HermesReadonlyMCPTests._check_isolated_mcp

    @unittest.skipUnless(os.environ.get('SLIME_TEST_LIVE_GATEWAY') == '1', '실제 게이트웨이 조회를 명시한 경우에만 실행')
    def test_isolated_hermes_mcp_queries_live_gateway(self):
        self._check_isolated_mcp(live_gateway=True)
