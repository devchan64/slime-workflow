"""미디어 재시도 쿼리와 Range가 관리 경로 선택을 바꾸지 않는지 확인한다."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from workflow.common.management_transport import is_management_runtime_request
from workflow.common.management_runtime import ManagementServiceRuntime


class MediaRetryRouteTests(unittest.TestCase):
    def test_retry_query_routes_to_same_service_with_range(self):
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
        for service,filename in [('kimodo','preview.mp4'),('music-heartmula','result.wav'),('sfx-dasheng-audiogen','result.wav')]:
            with self.subTest(service=service):
                route=MANAGEMENT_SERVICE_ROUTES[service]+'/jobs/test/'+filename+'?retry=1'
                self.assertTrue(is_management_runtime_request(route))
                seen=[]
                bindings={service:SimpleNamespace(request_handler_callback=lambda request:seen.append((request.path,request.headers['Range'])) or True)}
                runtime=ManagementServiceRuntime.__new__(ManagementServiceRuntime)
                runtime.runtime_closed_flag=False
                runtime.service_binding_records=bindings
                runtime.management_command_gateway=SimpleNamespace(handle=lambda request:False)
                request=SimpleNamespace(command='GET',path=route,headers={'Range':'bytes=0-3'})
                with patch.object(runtime.management_command_gateway,'handle',return_value=False):
                    self.assertTrue(runtime.dispatch_runtime_request(request))
                self.assertEqual(seen,[(route,'bytes=0-3')])
