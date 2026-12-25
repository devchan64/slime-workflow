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
