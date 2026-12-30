"""실제 등록 없이 게이트웨이 호출과 비교 파일 검증을 확인한다."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import publish_review as publish


class PublishReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch.object(publish.review, 'COMPARISON_ROOT', self.root))
        self.payload = dict(report_id='sample-r1', title='비교', html='안내', body_format='markdown',
                            notify_thread_id='12345678-1234-4321-8123-123456789abc',
                            items=[dict(id='cast', question='채택할까요?', focus='어깨띠')])
        self.report = None
        self.attempts = 0
        self.timeout = False

    def gateway(self, service, command, payload):
        self.assertEqual(service, publish.HERMES_SERVICE_NAME)
        if command == publish.commands.REPORT_LIST_COMMAND:
            return dict(reports=[publish.review.report_summary(self.report)] if self.report else [])
        if command == publish.commands.REPORT_CREATE_COMMAND:
            self.attempts += 1
            self.report = publish.review.create_report(deepcopy(payload), 'now')
            publish.review.attach_comparisons(self.report)
            if self.timeout:
                raise TimeoutError()
            return self.report
        if command == publish.commands.REPORT_GET_COMMAND:
            return self.report
        if command == publish.commands.REPORT_DELIVERY_COMMAND:
            return {k:self.report[k] for k in ('report_id', 'notify_thread_id')}
        self.fail(command)

    def submit(self, hashes=None, register=True):
        return publish.publish(self.payload, hashes, register=register, request=self.gateway)

    def test_only_explicit_registration(self):
        with self.assertRaises(ValueError):
            self.submit(register=False)
        self.assertEqual(self.attempts, 0)

    def test_lost_response_then_reuse_answered_report(self):
        self.timeout = True
        first = self.submit()
        self.assertTrue(first['unanswered'])
        self.assertIn('report=sample-r1', first['url'])
        self.report['items'][0]['status'] = 'done'
        self.assertFalse(self.submit()['unanswered'])
        self.assertEqual(self.attempts, 1)

    def test_item_and_recipient_drift_prevent_delivery(self):
        self.submit()
        self.report['items'][0]['focus'] = '다른 기준'
        with self.assertRaises(ValueError):
            self.submit()
        self.report['items'][0]['focus'] = '어깨띠'
        self.report['notify_thread_id'] = 'another'
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.attempts, 1)

    def test_incomplete_or_missing_attachments_fail_before_create(self):
        for manifest in ({}, {'cast':{}}, {'cast':{'before':'x','after':'y'}}):
            with self.assertRaises(ValueError):
                self.submit(manifest)
        self.assertEqual(self.attempts, 0)

    def test_all_images_checked_locally_and_remotely(self):
        folder = self.root/'sample-r1'/'cast'
        folder.mkdir(parents=True)
        expected = {}
        for slot in ('before','after','reference'):
            data = slot.encode()
            (folder/(slot+'.webp')).write_bytes(data)
            expected[slot] = sha256(data).hexdigest()
        manifest = {'cast':expected}
        with patch.object(publish, 'urlopen', side_effect=[BytesIO(k.encode()) for k in expected]):
            self.assertEqual(self.submit(manifest)['images'], 3)
        with patch.object(publish, 'urlopen', return_value=BytesIO(b'wrong')):
            with self.assertRaisesRegex(ValueError, '해시'):
                self.submit(manifest)
        (folder/'reference.webp').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '해시'):
            self.submit(manifest)
        self.assertEqual(self.attempts, 1)
