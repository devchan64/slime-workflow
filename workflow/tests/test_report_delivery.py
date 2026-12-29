from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from workflow.domains.hermes_agent import report_delivery as delivery, report_review


class ReportDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'reviews.sqlite3'
        self.thread = str(uuid4())
        self.request = dict(title='private title', html='private body',
                            items=[dict(id=i, question='private question') for i in 'abcd'])
        self.runner = Mock(return_value=subprocess.CompletedProcess([], 0))

    def call(self, action, **payload):
        return report_review.execute_review('hermes-report-' + action, dict(report_id='sample-r1', **payload), self.db)

    def approve(self, *items):
        return self.call('answer', answers=[dict(id=i, decision='approved') for i in items])

    def events(self):
        return self.call('delivery')['notifications']

    def dispatch(self):
        delivery.deliver_reviews(self.db, self.runner)

    def test_mixed_batch_one_notice_and_no_user_text(self):
        self.call('create', **self.request, notify_thread_id=self.thread)
        self.assertEqual([], self.events())
        self.call('answer', answers=[dict(id=i, decision='approved' if i!='c' else 'rejected') for i in 'abc'])
        self.assertEqual('waiting', self.events()[0]['status'])
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: self.dispatch(), range(2)))
        self.dispatch()
        self.runner.assert_called_once()
        args = self.runner.call_args.args[0]
        self.assertEqual(['queue', '--thread', self.thread, '--message'], args[1:5])
        self.assertIn('sample-r1', args[5])
        self.assertIn('2건', args[5])
        self.assertNotIn('private', args[5])
        self.assertEqual('--resume', args[-1])
        self.assertEqual('queued', self.events()[0]['status'])
        report = self.call('get')
        self.assertNotIn('notify_thread_id', report)
        self.assertEqual('approved', report['items'][0]['status'])

    def test_late_binding_is_immutable_and_not_retroactive(self):
        self.call('create', **self.request)
        self.approve('a')
        for _ in range(2):
            self.call('bind', notify_thread_id=self.thread)
        with self.assertRaises(ValueError):
            self.call('bind', notify_thread_id=str(uuid4()))
        with self.assertRaises(ValueError):
            self.approve('b', 'a')
        self.assertEqual([], self.events())
        self.approve('b')
        self.approve('c')
        self.dispatch()
        self.assertEqual(2, self.runner.call_count)

    def test_unknown_is_not_retried(self):
        self.call('create', **self.request, notify_thread_id=self.thread)
        self.runner.side_effect = [subprocess.TimeoutExpired('codex', 30), subprocess.CompletedProcess([], 1)]
        self.approve('a')
        self.approve('b')
        self.dispatch()
        self.dispatch()
        self.assertEqual(2, self.runner.call_count)
        self.assertEqual(['unknown', 'unknown'], [e['status'] for e in self.events()])

    def test_bad_target_rolls_back_creation_and_client_selects_owner(self):
        with self.assertRaises(ValueError):
            self.call('create', **self.request, notify_thread_id='--other')
        with patch.dict('os.environ', {'CODEX_THREAD_ID': self.thread}):
            self.assertEqual(self.thread, delivery.with_session({})['notify_thread_id'])
            explicit = str(uuid4())
            self.assertEqual(explicit, delivery.with_session({}, explicit)['notify_thread_id'])
            self.call('create', **self.request)
            self.assertIsNone(self.call('delivery')['notify_thread_id'])

    def test_cli_attaches_calling_session_only_at_creation(self):
        import json
        from workflow.common import management_gateway as gateway
        payload_file = self.db.with_suffix('.json')
        with patch.dict('os.environ', {'CODEX_THREAD_ID': self.thread}), \
                patch.object(gateway, 'execute_management_command', return_value={}) as send, \
                patch('builtins.print'):
            for command in ('hermes-report-create', 'hermes-report-get'):
                payload = {'report_id': 'sample-r1'}
                if command == 'hermes-report-create':
                    payload.update(self.request)
                payload_file.write_text(json.dumps(payload))
                gateway.execute_gateway_arguments('hermes-agent', [command, '--payload-file', str(payload_file)])
                expected = dict(payload, notify_thread_id=self.thread) if command == 'hermes-report-create' else payload
                self.assertEqual(expected, send.call_args.args[2])

    def test_bulk_review_saves_eighteen_memos_but_sends_one_notice(self):
        rows = [dict(id=f'item-{i}', question='private') for i in range(18)]
        self.request['items'] = rows
        self.call('create', **self.request, notify_thread_id=self.thread)
        for row in rows:
            self.call('memo', item_id=row['id'], memo='private note', memo_revision=0)
            self.dispatch()
        self.runner.assert_not_called()
        self.assertEqual([], self.events())
        self.call('answer', answers=[dict(id=row['id'], decision='rejected') for row in rows])
        self.dispatch()
        self.runner.assert_called_once()
        event, = self.events()
        self.assertEqual((0, 18, 18), (event['approved_count'], event['rejected_count'], event['memo_count']))
        self.assertTrue(all(item['memo'] == 'private note' for item in self.call('get')['items']))

    def test_partial_submission_counts_only_current_nonempty_memos(self):
        self.call('create', **self.request, notify_thread_id=self.thread)
        for key in 'abc':
            self.call('memo', item_id=key, memo='private', memo_revision=0)
        self.call('memo', item_id='a', memo='edited', memo_revision=1)
        self.call('memo', item_id='b', memo='', memo_revision=1)
        self.approve('a', 'b')
        self.approve('c')
        self.assertEqual([1, 1], [event['memo_count'] for event in self.events()])

    def test_pair_gets_rejections_and_changed_memos_without_private_text(self):
        coordinator = str(uuid4())
        self.call('create', **self.request, notify_thread_id=self.thread, coordinator_thread_id=coordinator)
        self.call('memo', item_id='a', memo='private note', memo_revision=0)
        self.call('memo', item_id='a', memo='private note', memo_revision=1)
        with self.assertRaises(ValueError):
            self.call('memo', item_id='a', memo='private conflict', memo_revision=1)
        self.call('answer', answers=[dict(id='d', decision='rejected')])
        self.approve('a')
        self.call('memo', item_id='a', memo='private update', memo_revision=2)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: self.dispatch(), range(2)))
        self.assertEqual(6, self.runner.call_count)
        self.assertEqual([0, 0, 1, 1, 1, 1], [e['memo_count'] for e in self.events()])
        self.assertEqual([1, 1, 0, 0, 0, 0], [e['rejected_count'] for e in self.events()])
        self.assertEqual([self.thread, coordinator] * 3, [e['thread_id'] for e in self.events()])
        for call in self.runner.call_args_list:
            args = call.args[0]
            self.assertIn('작성 세션은' if args[3] == self.thread else '총괄 세션은', args[5])
            self.assertNotIn('private', args[5])
            self.assertEqual('--resume', args[-1])

    def test_add_author_without_redirecting_legacy_notifications(self):
        import sqlite3
        from contextlib import closing
        author = str(uuid4())
        self.call('create', **self.request, notify_thread_id=self.thread)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO report_notifications VALUES (1,'sample-r1',1,'waiting','')")
        for _ in range(2):
            state = self.call('bind', notify_thread_id=self.thread, author_thread_id=author)
            self.assertEqual(self.thread, state['coordinator_thread_id'])
        with self.assertRaises(ValueError):
            self.call('bind', notify_thread_id=self.thread, author_thread_id=str(uuid4()))
        self.approve('a')
        self.dispatch()
        self.assertEqual(['solo', 'author', 'coordinator'], [e['role'] for e in self.events()])
        self.assertEqual([self.thread, author, self.thread], [c.args[0][3] for c in self.runner.call_args_list])

    def test_invalid_pairs_rollback_and_same_uuid_deduplicates(self):
        for fields in [dict(author_thread_id='invalid'), dict(author_thread_id=self.thread, coordinator_thread_id=self.thread)]:
            with self.assertRaises(ValueError):
                self.call('create', **self.request, notify_thread_id=self.thread, **fields)
        self.call('create', **self.request, notify_thread_id=self.thread, coordinator_thread_id=self.thread)
        self.approve('a')
        self.dispatch()
        self.runner.assert_called_once()
