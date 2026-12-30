from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.common.management_gateway import execute_gateway_arguments, resolve_management_command
from workflow.domains.hermes_agent import report_review as review
from workflow.domains.hermes_agent.service import HermesServiceManager


class ReportReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.database = Path(temp.name) / 'reviews.sqlite3'
        self.request = dict(report_id='demo-r1', title='검수', html='<p>본문</p>',
                            items=[dict(id=key, question=key+' 변경') for key in 'abc'])
        self.call('create', **self.request)

    def call(self, action, **payload):
        return review.execute_review('hermes-report-' + action, payload, self.database)

    def test_choice_survives_claim_and_rejects_mismatched_batch(self):
        key = 'scene-r1'
        choices = [dict(id='a', label='정면', decision='approved'),
                   dict(id='b', label='측면', decision='approved'),
                   dict(id='keep', label='현행 유지', decision='rejected')]
        self.call('create', report_id=key, title='장면', body_format='markdown', html='## 검수',
                  items=[dict(id='pose', question='구도', focus='**방향**', choices=choices),
                         dict(id='legacy', question='이전 방식')])
        legacy = dict(id='legacy', decision='rejected')
        for choice in ({}, {'choice_id':'keep'}, {'choice_id':'unknown'}):
            with self.assertRaises(ValueError):
                self.call('answer', report_id=key, answers=[legacy,dict(id='pose',decision='approved',**choice)])
            self.assertEqual(self.call('get', report_id=key)['items'][1]['status'], 'pending')
        self.call('answer', report_id=key, answers=[legacy,dict(id='pose',decision='approved',choice_id='b')])
        report = self.call('claim', report_id=key, item_id='pose')
        self.assertEqual(report['body_format'], 'markdown')
        self.assertEqual(report['items'][0]['choice_id'], 'b')
        self.assertEqual(report['items'][0]['focus'], '**방향**')

    def test_invalid_choices_cannot_create_report(self):
        accept = dict(id='a', label='채택', decision='approved')
        reject = dict(id='b', label='유지', decision='rejected')
        for other in (accept, dict(reject,id='pending'),dict(reject,label='채택'),dict(reject,decision='approved')):
            with self.assertRaises(ValueError):
                self.call('create', report_id='choices', title='검수', html='내용',
                          items=[dict(id='one',question='대상',choices=[accept,other])])

    def test_report_catalog_matches_review_commands(self):
        from workflow.domains.hermes_agent.capabilities import list_hermes_capability_catalog
        from workflow.domains.hermes_agent.command_ids import REPORT_COMMANDS

        records = list_hermes_capability_catalog()['records']
        reports = {row['command']: row for row in records if row['command'] in REPORT_COMMANDS}
        self.assertEqual(set(reports), set(review.FIELDS))
        for command, expected in review.FIELDS.items():
            with self.subTest(command=command):
                schema = reports[command]['payload_schema']
                self.assertEqual(set(schema['required']), expected)
                optional = {'notify_thread_id', 'body_format'} if command == 'hermes-report-create' else set()
                if command in ('hermes-report-bind', 'hermes-report-create'):
                    optional.update({'author_thread_id', 'coordinator_thread_id'})
                self.assertEqual(set(schema['properties']), expected | optional)
                self.assertFalse(schema['additionalProperties'])

        create = reports['hermes-report-create']['payload_schema']['properties']
        self.assertRegex('demo-r1', create['report_id']['pattern'])
        self.assertNotRegex('invalid/id', create['report_id']['pattern'])
        self.assertEqual(create['items']['items']['required'], ['id', 'question'])
        answer = reports['hermes-report-answer']
        self.assertEqual(answer['interfaces'], ['gui', 'mcp'])
        self.assertEqual(reports['hermes-report-memo']['interfaces'], ['gui', 'mcp'])
        answers = answer['payload_schema']['properties']['answers']
        self.assertEqual((answers['minItems'], answers['maxItems']), (1, 100))
        self.assertEqual(answers['items']['properties']['decision']['enum'], ['approved', 'rejected'])
        finish = reports['hermes-report-finish']['payload_schema']['properties']
        self.assertRegex('a' * 32, finish['claim_id']['pattern'])

    def test_comparisons_are_local_and_never_saved_in_answers(self):
        root = self.database.parent / 'comparisons'
        directory = root / 'demo-r1' / 'a'
        directory.mkdir(parents=True)
        before = directory / 'before.webp'
        after = directory / 'after.webp'
        before.write_bytes(b'before')
        with patch.object(review, 'COMPARISON_ROOT', root):
            def first_item():
                return self.call('get', report_id='demo-r1')['items'][0]

            self.assertIsNone(first_item()['comparison'])
            with self.assertRaisesRegex(ValueError, '비교 이미지'):
                self.call('answer', report_id='demo-r1', answers=[
                    dict(id='b', decision='approved'), dict(id='a', decision='approved')])
            self.assertEqual(self.call('get', report_id='demo-r1')['items'][1]['status'], 'pending')
            after.symlink_to(before)
            self.assertIsNone(first_item()['comparison'])
            after.unlink()
            after.touch()
            self.assertIsNone(first_item()['comparison'])
            after.write_bytes(b'after')
            reference = directory / 'reference.webp'
            reference.touch()
            self.assertIsNone(first_item()['comparison'])
            reference.write_bytes(b'ref')
            self.assertEqual(first_item()['comparison']['reference'], str(reference))
            reference.unlink()
            result = self.call('answer', report_id='demo-r1', answers=[dict(id='a', decision='approved')])
            self.assertEqual(result['items'][0]['comparison'], dict(before=str(before), after=str(after)))
            self.assertNotIn('comparison', result['items'][1])
        self.assertNotIn('comparison', self.call('get', report_id='demo-r1')['items'][0])

    def test_shared_cli_and_gui(self):
        command = 'hermes-report-get'
        payload = dict(report_id='demo-r1')
        self.assertEqual(resolve_management_command('hermes-agent', command, payload),
                         ('POST', '/hermes-agent/' + command))
        with patch.object(review, 'execute_review', wraps=review.execute_review) as adapter:
            original = adapter._mock_wraps
            adapter.side_effect = lambda cmd, data: original(cmd, data, self.database)
            record = HermesServiceManager.execute_hermes_command(None, command, payload)
        self.assertEqual(record['html'], self.request['html'])
        self.assertEqual(self.call('list')['reports'][0]['path'], record['path'])
        with self.assertRaisesRegex(ValueError, '리포트 페이지'):
            execute_gateway_arguments('hermes-agent', ['hermes-report-answer', '--payload-file', 'unused'])

    def test_memo_persists_independently_of_decisions(self):
        target = dict(report_id='demo-r1', item_id='a')
        self.call('memo', **target, memo='투구 확인', memo_revision=0)
        item = self.call('get', report_id='demo-r1')['items'][0]
        self.assertEqual((item['status'], item['memo'], item['memo_revision']), ('pending', '투구 확인', 1))
        self.assertTrue(item['memo_saved_at'])
        self.call('answer', report_id='demo-r1', answers=[dict(id='a', decision='rejected')])
        for memo, revision in [('덮어쓰기', 0), ('가' * 2001, 1), (None, 1), ('오류', True)]:
            with self.assertRaises(ValueError):
                self.call('memo', **target, memo=memo, memo_revision=revision)
        items = self.call('get', report_id='demo-r1')['items']
        self.assertEqual(items[0]['memo'], '투구 확인')
        self.assertNotIn('memo', items[1])
        cleared = self.call('memo', **target, memo='', memo_revision=1)['items'][0]
        self.assertEqual((cleared['status'], cleared['memo'], cleared['memo_revision']), ('rejected', '', 2))
        with self.assertRaisesRegex(ValueError, '리포트 페이지'):
            execute_gateway_arguments('hermes-agent', ['hermes-report-memo', '--payload-file', 'unused'])

    def test_atomic_decisions_and_exclusive_claim(self):
        key = dict(report_id='demo-r1')
        approved = dict(id='a', decision='approved')
        with self.assertRaises(ValueError):
            self.call('answer', **key, answers=[approved, dict(id='unknown', decision='approved')])
        self.assertEqual(self.call('get', **key)['items'][0]['status'], 'pending')
        self.call('answer', **key, answers=[approved, dict(id='b', decision='rejected')])
        with self.assertRaises(ValueError):
            self.call('answer', **key, answers=[approved])
        for item in 'bc':
            with self.assertRaises(ValueError):
                self.call('claim', **key, item_id=item)
        with ThreadPoolExecutor(2) as pool:
            attempts = [pool.submit(self.call, 'claim', **key, item_id='a') for _ in range(2)]
        self.assertEqual(sum(isinstance(f.exception(), ValueError) for f in attempts), 1)
        claim = self.call('get', **key)['items'][0]['claim_id']
        with self.assertRaises(ValueError):
            self.call('finish', **key, item_id='a', claim_id='wrong', result='완료')
        self.call('finish', **key, item_id='a', claim_id=claim, result='검증 완료')
        items = self.call('get', **key)['items']
        self.assertEqual([item['status'] for item in items], ['done', 'rejected', 'pending'])
        self.assertEqual(items[0]['result'], '검증 완료')

    def test_list_counts_decisions_after_processing(self):
        def summary():
            row = self.call('list')['reports'][0]
            self.assertTrue({'html', 'items', 'claim_id'}.isdisjoint(row))
            return row['progress']

        key = dict(report_id='demo-r1')
        self.assertEqual(summary(), dict(total=3, approved=0, rejected=0, processing=0, done=0))
        self.call('answer', **key, answers=[dict(id='a', decision='approved'), dict(id='b', decision='rejected')])
        self.assertEqual(summary(), dict(total=3, approved=1, rejected=1, processing=0, done=0))
        claim = self.call('claim', **key, item_id='a')['items'][0]['claim_id']
        self.assertEqual(summary(), dict(total=3, approved=1, rejected=1, processing=1, done=0))
        self.call('finish', **key, item_id='a', claim_id=claim, result='완료')
        self.call('answer', **key, answers=[dict(id='c', decision='rejected')])
        self.assertEqual(summary(), dict(total=3, approved=1, rejected=2, processing=0, done=1))

    def test_immutable_request(self):
        for changes in ({}, dict(report_id='../escape'), dict(report_id='new', items=[]),
                        dict(report_id='new', items=self.request['items'] * 2),
                        dict(report_id='new', items=[dict(id='x', question='?', status='approved')])):
            with self.assertRaises(ValueError):
                self.call('create', **(self.request | changes))
