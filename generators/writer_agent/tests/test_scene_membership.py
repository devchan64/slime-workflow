"""실제 집필 형식의 임시 자료로 소속 이동·동시 편집과 복구를 검증한다."""
from multiprocessing import get_context
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import yaml
import unittest
from unittest.mock import patch

from generators.writer_agent.agent import apply_reviewed_proposal
from generators.writer_agent.documents import allow_document_write, read_yaml_document, write_atomic_bytes
from generators.writer_agent.jobs import resolve_job_directory
from generators.writer_agent.story_edit import propose_story_body_edit, propose_story_membership_edit
from generators.writer_agent.story_consistency import inspect_scene_membership_consistency
from generators.writer_agent.story_ontology import STORY_REGISTER_PATH, read_story_scene_evidence


def prepare_membership_fixture(design_root, lore_root):
    """네 번째 장면은 두 번째 사건으로만 순서를 유지하며 이동할 수 있다."""
    register = design_root / STORY_REGISTER_PATH
    register.parent.mkdir(parents=True)
    manuscript = lore_root / 'world/character-story/garam'
    (manuscript / 'scenes').mkdir(parents=True)
    guide = 'scenario.md'
    (manuscript / guide).write_text('# 예제 시나리오\n')
    records = []

    def add(identifier, level, parent, order, source=guide):
        records.append(dict(classification_id=identifier, level=level, parent_id=parent,
                            order=order, source=source, title='예제'))

    add('CS-GARAM', 'story', None, 1)
    add('CS-GARAM-PT00', 'part', 'CS-GARAM', 1)
    add('CS-GARAM-CH001', 'chapter', 'CS-GARAM-PT00', 1)
    for number, scenes in enumerate(((1, 2, 3, 4), (5,), (6,)), 1):
        event = f'CS-GARAM-EV{number:03d}'
        add(event, 'event', 'CS-GARAM-CH001', number)
        for order, scene in enumerate(scenes, 1):
            identifier = f'CS-GARAM-SC{scene:04d}'
            source = f'scenes/{identifier}.md'
            add(identifier, 'scene', event, order, source)
            (manuscript / source).write_text(f'# {identifier} 예제\n\n## 대화\n\n**화자** 안녕.\n')
    register.write_text(yaml.safe_dump(dict(schema_version=6, status='active', records=records),
                                       allow_unicode=True, sort_keys=False))


class StoryMembershipIntegration(unittest.TestCase):
    def test_history_and_unadopted_reviews_are_read_only(self):
        config = dict(write_roots=['world'], excluded_roots=[], protected_paths=[])
        for path in ('garam/history/retired-id-map.md', 'saenyeok/reviews/notes.md', 'history/retired-id-map.md', 'reviews/pass-10/review-r1.md',
                     'illustrated-edition/episode-reviews/notes.md'):
            self.assertFalse(allow_document_write(config, 'world/character-story/' + path))
        self.assertTrue(allow_document_write(config, 'world/character-story/garam/scenes/CS-GARAM-SC0001.md'))

    def test_archive_is_explicit_lookup_only(self):
        from generators.writer_agent.design_references import read_design_references
        from generators.writer_agent.index import learn_document_index, load_current_index, EMBEDDING_VECTOR_DIMENSIONS
        from generators.writer_agent.documents import scan_workspace_documents

        with TemporaryDirectory() as tmp:
            docs = Path(tmp) / 'docs'
            state = Path(tmp) / 'state'
            state.mkdir()
            config = dict(document_root=str(docs), state_root=str(state),
                          write_roots=['world'], protected_paths=[], excluded_roots=[])
            base = docs / 'world/character-story'
            for name in ('history', 'reviews/pass-10', 'illustrated-edition/episode-reviews'):
                (base / name).mkdir(parents=True)
                (base / name / 'old.md').write_text('# 보류\n\n미채택 자료\n')
            archive = base / 'history/old.md'
            archive.write_text('# 과거\n\n[현행](../active.md)\n')
            (base / 'history/map.yaml').write_text('previous_id: old\n')
            (base / 'active.md').write_text('# 현행\n\n[과거](history/old.md)\n')
            active = 'world/character-story/active.md'
            history = 'world/character-story/history/old.md'
            self.assertEqual(read_design_references(config, dict(target=active))['total'], 0)
            self.assertEqual(read_design_references(config, dict(target=history))['total'], 2)
            vector = lambda _: [1.0] * EMBEDDING_VECTOR_DIMENSIONS
            with patch('workflow.domains.hermes_agent.documents.index.scan_workspace_documents',
                       side_effect=lambda cfg: scan_workspace_documents(cfg, include_story_archive=True)):
                learn_document_index(config, vector, lambda _: None)
            with self.assertRaisesRegex(ValueError, '오래'):
                load_current_index(config)
            learn_document_index(config, vector, lambda _: None)
            archive.write_text('# 과거\n\n다른 기록\n')
            entries, chunks = load_current_index(config)
            self.assertEqual(list(entries), [active])
            self.assertEqual(entries[active]['incoming'], 0)
            self.assertEqual(entries[active]['links'], [])
            self.assertEqual({chunk['path'] for chunk in chunks}, {active})

    def test_active_graph_follows_parent_order_and_rejects_archives(self):
        from generators.writer_agent.story_ontology import ordered_story_records
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'scenes').mkdir()
            (root / 'history').mkdir()
            (root / 'history/old.md').touch()
            rows = []
            parent = None
            for key, level in [('CS-GARAM', 'story'), ('CS-GARAM-PT00', 'part'), ('CS-GARAM-CH001', 'chapter'),
                               ('CS-GARAM-EV001', 'event'), ('CS-GARAM-SC0001', 'scene')]:
                source = f'scenes/{key}.md'
                (root / source).touch()
                rows.append(dict(classification_id=key, level=level, title=key,
                                 source=source, parent_id=parent, order=1))
                parent = key
            register = dict(schema_version=6, status='active', records=list(reversed(rows)))
            self.assertEqual(ordered_story_records(register, root), rows)
            with self.assertRaisesRegex(ValueError, '형식'):
                ordered_story_records(dict(register, scene_count=1), root)
            rows[-1]['order'] = 2
            with self.assertRaisesRegex(ValueError, '순서'):
                ordered_story_records(register, root)
            rows[-1]['order'] = 1
            rows[-2]['source'] = 'history/old.md'
            with self.assertRaisesRegex(ValueError, '경로'):
                ordered_story_records(register, root)

    def test_generic_edits_cannot_restore_membership_tables(self):
        from generators.writer_agent.story_consistency import validate_story_document_change

        path = 'world/character-story/garam/scenes/CS-GARAM-SC0001.md'
        text = '# CS-GARAM-SC0001 첫 장면\n\n본문\n'
        validate_story_document_change(path, text, text + '## 연출\n')
        with self.assertRaisesRegex(ValueError, '표제'):
            validate_story_document_change(path, text, text.replace('첫 장면', '새 제목'))
        with self.assertRaisesRegex(ValueError, '소속'):
            validate_story_document_change(path, text, text + '[CS-GARAM-EP00 공용 팔레트](old.md)\n')
        with self.assertRaisesRegex(ValueError, '목록'):
            validate_story_document_change('world/character-story/garam/scenes/guide.md', '# 연출\n',
                                           '# 연출\n[CS-GARAM-SC0001 첫 장면](CS-GARAM-SC0001.md)\n')

    def test_recover_membership_and_reject_obsolete_proposal(self):
        with TemporaryDirectory() as temporary_directory:
            temporary_workspace_root = Path(temporary_directory)
            design_document_root = temporary_workspace_root / 'docs'
            story_root = temporary_workspace_root / 'lore'
            prepare_membership_fixture(design_document_root, story_root)
            writer_state_root = temporary_workspace_root / 'state'
            writer_state_root.mkdir()
            workspace_config_values = dict(story_document_root=str(story_root), lore_document_root=str(story_root), document_root=str(design_document_root), state_root=str(writer_state_root),
                                           write_roots=['world'], excluded_roots=[], protected_paths=[], catalog_path=None)
            original_scene_record = read_story_scene_evidence(workspace_config_values, {'scene_id':'CS-GARAM-SC0004'})
            membership_edit_request = {key:original_scene_record[key] for key in ('scene_id','revision','source_hash')}
            membership_edit_request['event_id'] = 'CS-GARAM-EV002'
            membership_job_receipt = propose_story_membership_edit(workspace_config_values, membership_edit_request)
            proposal_job_root = resolve_job_directory(workspace_config_values, membership_job_receipt['id'])
            membership_proposal_record = read_yaml_document(proposal_job_root / 'proposal.yaml')

            def interrupt_membership_apply():
                def write_and_interrupt(current_target_path, source_document_bytes):
                    write_atomic_bytes(current_target_path, source_document_bytes)
                    if current_target_path.name == 'classification.yaml':
                        os._exit(73)
                with patch('generators.writer_agent.agent.write_atomic_bytes', side_effect=write_and_interrupt):
                    apply_reviewed_proposal(workspace_config_values, proposal_job_root, membership_proposal_record)

            interrupted_worker_process = get_context('fork').Process(target=interrupt_membership_apply)
            interrupted_worker_process.start()
            interrupted_worker_process.join(60)
            self.assertEqual(interrupted_worker_process.exitcode, 73)
            apply_result_record = apply_reviewed_proposal(workspace_config_values, proposal_job_root, membership_proposal_record)
            self.assertEqual(apply_result_record['paths'], [STORY_REGISTER_PATH])
            self.assertEqual(inspect_scene_membership_consistency(workspace_config_values)['issues'], [])
            moved_scene_record = read_story_scene_evidence(workspace_config_values, {'scene_id':'CS-GARAM-SC0004'})
            self.assertEqual(moved_scene_record['event'], 'CS-GARAM-EV002')
            self.assertEqual(moved_scene_record['text'], original_scene_record['text'])
            with self.assertRaisesRegex(ValueError, '판본'):
                propose_story_membership_edit(workspace_config_values, membership_edit_request)

            request = {key: moved_scene_record[key] for key in ('scene_id', 'revision', 'source_hash')}
            with self.assertRaisesRegex(ValueError, '재편성'):
                propose_story_membership_edit(workspace_config_values, dict(request, event_id='CS-GARAM-EV003'))
            manuscript = story_root / moved_scene_record['source']
            self.assertEqual(moved_scene_record['text'], manuscript.read_text())
            original = manuscript.read_text()
            manuscript.write_text(original + '\n[CS-GARAM-CH001 장](../reading-order.md) · [CS-GARAM-EV001 사건](old.md)\n')
            issues = inspect_scene_membership_consistency(workspace_config_values)['issues']
            self.assertEqual([issue['scene_id'] for issue in issues], ['CS-GARAM-SC0004'])
            manuscript.write_text(original)
            heading = next(line for line in moved_scene_record['text'].splitlines() if line.startswith('## '))
            with self.assertRaisesRegex(ValueError, '구조'):
                propose_story_body_edit(workspace_config_values, dict(request, before=heading, after='## 변경'))
            fragment = next(line for line in moved_scene_record['text'].splitlines()
                            if line.startswith('**') and moved_scene_record['text'].count(line) == 1)
            receipt = propose_story_body_edit(workspace_config_values, dict(
                request, before=fragment, after=fragment + ' 임시 검증'))
            job = resolve_job_directory(workspace_config_values, receipt['id'])
            apply_reviewed_proposal(workspace_config_values, job, read_yaml_document(job / 'proposal.yaml'))
            self.assertEqual(manuscript.read_text(), moved_scene_record['text'].replace(fragment, fragment + ' 임시 검증'))
