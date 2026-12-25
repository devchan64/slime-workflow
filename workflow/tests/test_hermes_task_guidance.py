from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path

from workflow.domains.hermes_agent.worker import prepare_task_guidance


class TaskGuidanceTests(unittest.TestCase):
    def test_writer_and_other_domain_guides_follow_request(self):
        root = Path(__file__).resolve().parents[2]
        for prompt, name, marker in [('작가 AI 문서 수정', 'writer', '[작가 AI 요청 제안]'), ('도시 맵 변경', 'city', '[도시 맵 변경 제안]'), ('건물 앵커', 'building', '[건물 앵커 제안]'), ('맵 캡처', 'capture', '[검수 캡처 제안]'), ('영상 생성', 'video', '[동작·영상')]:
            with self.subTest(prompt=prompt), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                prepare_task_guidance(directory, root, {'prompt': prompt})
                self.assertIn('/control/task-guides/' + name + '.txt', (directory / 'task-guidance.txt').read_text())
                self.assertIn(marker, (directory / 'task-guides' / (name + '.txt')).read_text())

    def test_specific_image_request_keeps_user_text_and_excludes_old_coding_subject(self):
        prompt = '참조 이미지로 새로운 480p 이미지를 만들고 싶다.'
        request = {'prompt': prompt, 'context': {'messages': [{'role': 'user', 'content': '코드 수정'}]}}
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            prepare_task_guidance(directory, Path(__file__).resolve().parents[2], request)
            query = (directory / 'query.txt').read_text()
            guidance = (directory / 'task-guidance.txt').read_text()
            self.assertEqual(query.split('[사용자 원문]\n', 1)[1], prompt)
            self.assertNotIn(prompt, guidance)
            self.assertIn('/control/task-guides/image.txt', guidance)
            self.assertIn('generation-request/SKILL.md', guidance)
            self.assertNotIn('generator-development', guidance)
            self.assertNotIn('[음악·효과음 위임 제안]', query)
            self.assertIn('MiniMax', (directory / 'task-guides/image.txt').read_text())
            self.assertIn('HERMES_QUESTION_FORM', guidance)
            self.assertIn('별도 GPU 양도 동의를 묻지 마세요', guidance)


class WorkerQueryPreparationTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workflow_root_path = Path(__file__).resolve().parents[2]

    def test_external_model_receives_only_original_prompt(self):
        from workflow.domains.hermes_agent.worker import _prepare_worker_query

        worker_request_record = {'prompt': '코드 검토', 'context': {'messages': [{'role': 'user', 'content': '이전 요청'}]}}
        _prepare_worker_query(
            self.worker_job_path, self.workflow_root_path, worker_request_record,
            multi_workspace=False, openai_mode=True,
        )
        self.assertEqual((self.worker_job_path / 'query.txt').read_text(), '코드 검토')
        self.assertEqual(list((self.worker_job_path / 'task-guides').iterdir()), [])
        self.assertFalse((self.worker_job_path / 'task-guidance.txt').exists())

    def test_multi_repository_rewrites_guidance_but_preserves_user_paths(self):
        original_user_prompt = '코드 검토 /workspace/workflow/example.py'
        prepare_task_guidance(
            self.worker_job_path, self.workflow_root_path.parent, {'prompt': original_user_prompt}, multi_workspace=True,
        )
        prepared_query_text = (self.worker_job_path / 'query.txt').read_text()
        self.assertTrue(prepared_query_text.endswith(original_user_prompt))
        self.assertIn('/workspace/slime-workflow/workflow/domains/hermes_agent/skills/', prepared_query_text)
        self.assertNotIn('/workspace/slime-workflow/slime-workflow/', prepared_query_text)

    def test_project_environment_rejects_missing_python_and_linked_directory(self):
        from workflow.domains.hermes_agent.worker import _resolve_project_environment

        with self.assertRaises(ValueError):
            _resolve_project_environment(self.worker_job_path)
        linked_environment_path = self.worker_job_path / 'environment'
        (linked_environment_path / 'bin').mkdir(parents=True)
        (linked_environment_path / 'bin/python').touch()
        (self.worker_job_path / '.venv').symlink_to(linked_environment_path)
        with self.assertRaises(ValueError):
            _resolve_project_environment(self.worker_job_path)


class TaskGuideCatalogTests(unittest.TestCase):
    def test_video_guidance_distinguishes_missing_disabled_and_enabled_preference(self):
        from workflow.domains.hermes_agent.task_guide_catalog import build_task_guide_catalog

        for worker_request_record, includes_priority_policy, requires_explicit_service in (
            ({}, False, False),
            ({'minimax_preferred': False}, False, True),
            ({'minimax_preferred': True}, True, True),
        ):
            with self.subTest(request=worker_request_record):
                _, video_guide_text = build_task_guide_catalog(worker_request_record, None)['video']
                self.assertEqual('[MiniMax 우선 정책]' in video_guide_text, includes_priority_policy)
                self.assertEqual('explicit_service' in video_guide_text, requires_explicit_service)

    def test_hub_guidance_uses_current_session_only(self):
        from workflow.domains.hermes_agent.task_guide_catalog import build_task_guide_catalog

        valid_session_id = 'a' * 32
        _, observer_guide_text = build_task_guide_catalog({}, valid_session_id)['observer']
        self.assertIn('출처 세션 ID: ' + valid_session_id, observer_guide_text)
        for invalid_session_id in (None, 'a' * 31, 'g' * 32):
            with self.subTest(session=invalid_session_id):
                _, observer_guide_text = build_task_guide_catalog({}, invalid_session_id)['observer']
                self.assertNotIn('[Agent Hub 협업]', observer_guide_text)
                self.assertNotIn(valid_session_id, observer_guide_text)

    def test_report_session_takes_precedence_over_context_session(self):
        worker_request_record = {
            'prompt': 'Agent Hub 상태 조회',
            'report_session_id': 'b' * 32,
            'context': {'session_id': 'a' * 32},
        }
        with tempfile.TemporaryDirectory() as temporary_job_directory:
            worker_job_path = Path(temporary_job_directory)
            prepare_task_guidance(worker_job_path, Path(__file__).resolve().parents[2], worker_request_record)
            observer_guide_text = (worker_job_path / 'task-guides/observer.txt').read_text()
            self.assertIn('출처 세션 ID: ' + 'b' * 32, observer_guide_text)
            self.assertNotIn('a' * 32, observer_guide_text)


class CommonTaskGuidanceTests(unittest.TestCase):
    def test_document_actions_are_recognized_only_at_start(self):
        from workflow.domains.hermes_agent.worker import _document_request_guidance

        self.assertIn('조회 판본', _document_request_guidance('장면 본문 제안\n{}'))
        self.assertIn('작가 문서 수정 접수', _document_request_guidance('작가 AI 직접 접수: a/b.md'))
        self.assertEqual(_document_request_guidance('예시\n장면 본문 제안'), '')

    def test_observation_includes_service_states_without_private_details(self):
        from workflow.common import generator_availability
        from workflow.domains.hermes_agent.worker import _generator_availability_guidance

        generator_status_snapshot = {
            'observed_at': '2026-12-25',
            'services': {'first': {'state': 'ready', 'path': '/private'}, 'second': {}, 'invalid': None},
        }
        with patch.object(generator_availability, 'read_fresh_availability', return_value=generator_status_snapshot), \
             patch.object(generator_availability, 'read_priorities', return_value={'image': ['first']}):
            generator_status_text = _generator_availability_guidance()
        self.assertIn('{"first": "ready", "second": "unknown"}', generator_status_text)
        self.assertIn('{"image": ["first"]}', generator_status_text)
        self.assertNotIn('/private', generator_status_text)

    def test_missing_observation_and_unreadable_priorities_have_distinct_messages(self):
        from workflow.common import generator_availability
        from workflow.domains.hermes_agent.worker import _generator_availability_guidance

        with patch.object(generator_availability, 'read_fresh_availability', return_value=None), \
             patch.object(generator_availability, 'read_priorities', side_effect=[{}, OSError('private')]):
            self.assertIn('최신 관측이 없어', _generator_availability_guidance())
            self.assertIn('우선순위 또는 관측을 읽을 수 없어', _generator_availability_guidance())
