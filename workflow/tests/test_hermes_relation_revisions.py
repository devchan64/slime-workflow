import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent.documents import relation_review as review
from workflow.domains.hermes_agent.documents.agent import build_document_change
from workflow.domains.hermes_agent.writer_direct_bridge import submit_requested_edit


class RelationRevisionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = dict(state_root=str(self.root), document_root=str(self.root))

    def change(self, path, before, after):
        change = build_document_change(path, before, after)
        (self.root / path).write_text(after)
        review.register_revision(self.config, [change], review.changed_passages([change]))
        return change['after_hash']

    def rows(self):
        return review.list_reviews(self.config)['items']

    def approve(self):
        revision = self.change('rule.md', None, 'spec')
        self.change('doc.md', None, 'A\nB')
        row = next(row for row in self.rows() if row['source']=='B')
        proposal = dict(rule='SYS-0001', rule_path='rule.md', rule_revision=revision, citation='B')
        with review.relation_database(self.config) as db, db:
            db.execute("UPDATE passage SET suggestion=?,status='pending' WHERE id=?", (json.dumps(proposal),row['id']))
        review.decide_relation(self.config, row['id'], 'approved')
        return row['id']

    def test_failed_extraction_retries_only_unresolved_passages(self):
        from workflow.domains.hermes_agent.documents import design_references, documents, prepare, runtime

        approved_id = self.approve()
        queued_id = next(row['id'] for row in self.rows() if row['source'] == 'A')
        identifiers = [approved_id, queued_id]
        self.enterContext(patch.object(documents, 'scan_workspace_documents', return_value={}))
        self.enterContext(patch.object(design_references, 'rule_documents', return_value=['rule']))
        self.enterContext(patch.object(prepare, 'lock_gpu_runtime'))
        self.enterContext(patch.object(runtime, 'start_managed_server'))
        suggest = self.enterContext(patch.object(review, 'suggest_passage_relation'))
        suggest.side_effect = [ValueError('일시 오류'), None]

        review.process_relations(self.config, identifiers)
        statuses = {row['id']: row['status'] for row in self.rows()}
        self.assertEqual(statuses[queued_id], 'failed')
        self.assertEqual(statuses[approved_id], 'approved')

        with patch.object(review, 'schedule_relations') as schedule:
            with self.assertRaises(ValueError):
                review.retry_relation(self.config, approved_id)
            review.retry_relation(self.config, queued_id)
            schedule.assert_called_once_with(self.config, [queued_id])
        review.process_relations(self.config, identifiers)
        statuses = {row['id']: row['status'] for row in self.rows()}
        self.assertEqual(statuses[queued_id], 'no_relation')
        self.assertEqual(statuses[approved_id], 'approved')
        self.assertEqual(suggest.call_count, 2)

    def test_shift_and_ambiguity(self):
        prior = self.approve()
        revision = self.change('doc.md', 'A\nB', 'C\nA\nB')
        rows = self.rows()
        inherited = next(row for row in rows if row['status']=='approved')
        self.assertEqual((inherited['line'],inherited['revision']), (3,revision))
        self.assertEqual(next(row for row in rows if row['id']==prior)['history'][0]['status'], 'approved')
        revision = self.change('doc.md', 'C\nA\nB', 'C\nB\nA\nB')
        duplicates = [r for r in self.rows() if r['source']=='B' and r['revision']==revision]
        self.assertEqual([(r['line'],r['status']) for r in sorted(duplicates,key=lambda r:r['line'])],
                         [(2,'queued'),(4,'queued')])

    def test_rule_revision_invalidates_review_and_search(self):
        prior = self.approve()
        self.change('rule.md','spec','new spec')
        row = next(r for r in self.rows() if r['id']==prior)
        self.assertTrue(row['can_retry'])
        self.assertEqual(row['status'],'recheck')
        self.assertEqual(row['history'][-1]['suggestion']['citation'],'B')
        chunks = [dict(path='doc.md',start=0,end=3)]
        review.attach_approved_relations(self.config, {'doc.md':dict(text='A\nB',hash=row['revision'])}, chunks)
        self.assertNotIn('approved_relations',chunks[0])

    def test_apply_returns_bounded_receipt(self):
        payload = dict(id='20261209-170000-1234abcd',proposal_hash='f'*64)
        dispatch = Mock(return_value={'status':'applied','relation_passages':[{'source':'가'*5000}]})
        receipt = submit_requested_edit('장면 제안 적용\n'+json.dumps(payload),'job',dispatch)
        self.assertEqual(receipt,{'id':payload['id'],'status':'applied'})
        self.assertLess(len(json.dumps(receipt).encode())+1,4096)
        dispatch.assert_called_once_with('hermes-story-apply',payload)
