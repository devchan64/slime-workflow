import unittest
import json
import shutil
import tempfile
from pathlib import Path

from workflow.domains.hermes_agent.workflow_skills import select_workflow_skills, load_skill_registry, SKILL_ROOT


def selected_skill_content(workspace, prompt, context=None):
    """실제 작업자처럼 선택된 파일의 내용을 확인한다."""
    root = Path(workspace) / SKILL_ROOT
    names = select_workflow_skills(prompt, context, workspace)
    return '\n'.join((root / name / 'SKILL.md').read_text(encoding='utf-8') for name in names)


class WorkflowSkillTests(unittest.TestCase):
    def test_tool_page_requests_select_development_guidance(self):
        for prompt in ('워크플로 페이지 추가', '워크플로 화면 만들기', '도구 페이지 생성', '관리도구페이지 추가', '관리 화면 만들기', 'create a tool page'):
            with self.subTest(prompt=prompt):
                self.assertIn('generator-development', select_workflow_skills(prompt))
        self.assertNotIn('generator-development', select_workflow_skills('미레 한 컷 생성'))

    def test_field_baseline_selects_capture_guidance_and_states_execution_limit(self):
        for prompt in ('필드 베이스라인 보강', '각 필드 이글아이뷰', '필드 조감도'):
            with self.subTest(prompt=prompt):
                self.assertIn('map-asset-review', select_workflow_skills(prompt))
        guidance = selected_skill_content(Path(__file__).resolve().parents[2], '각 필드 이글아이뷰')
        self.assertIn('map-review capture --payload-file', guidance)
        self.assertIn('격리된 헤르메스 작업자는 이 CLI나 게이트웨이를 실행할 수 없다', guidance)

    def test_body_mannequin_skill_selection_and_followup(self):
        for prompt in ('남성형 마네킹을 만들어줘', '관절 신체를 여성형으로 조정해줘', 'body mannequin image'):
            with self.subTest(prompt=prompt):
                self.assertIn('body-mannequin', select_workflow_skills(prompt))
        context = {'messages': [{'role': 'user', 'content': '남성형 마네킹을 만들어줘'}]}
        self.assertIn('body-mannequin', select_workflow_skills('결과를 확인해줘', context))
        self.assertNotIn('body-mannequin', select_workflow_skills('건물 이미지를 만들어줘'))

    def test_writer_document_skill_is_selected_and_describes_current_limits(self):
        guidance = selected_skill_content(Path(__file__).resolve().parents[2], '세계관 문서를 수정해줘')
        self.assertIn('writer-document', select_workflow_skills('세계관 문서를 수정해줘'))
        for request in ('가람의 캐릭터 말투 정리', '프롤로그 대사, 지문 검수', '엑스트라 번호 확인',
                        '대본, 지시 작성 가이드', '프롤로그 대본 작성', '36번 장면 연출 지시 작성',
                        '다음 삽화 준비', '다음삽화준비', '삽화지시 수정', '삽화 제작 지시 검토', '삽화 검수'):
            with self.subTest(request=request):
                self.assertIn('writer-document', select_workflow_skills(request))
        self.assertIn('writer-document', select_workflow_skills('캐릭터 스토리 삽화를 지정하기 전에 기존 그림을 찾아줘'))
        self.assertIn('target_path', guidance)
        self.assertIn('기존 문단 한 개의 교체 제안', guidance)
        self.assertIn('원본 적용은 전체 변경안과 근거를 검토', guidance)

    def test_short_form_submission_selects_generation_skill(self):
        for prompt in ('이 폼을 접수해줘', '대기열에 넣어줘', '시드를 42로 변경해줘'):
            with self.subTest(prompt=prompt):
                self.assertIn('generation-request',select_workflow_skills(prompt))

    def test_natural_form_edit_selects_generation_skill(self):
        self.assertIn('generation-request', select_workflow_skills('지붕을 파란색으로 바꿔줘'))
        self.assertIn('generation-request', select_workflow_skills('대기열에 추가해줘'))
    def test_building_anchor_guidance_requires_observation_and_confirmation(self):
        root=Path(__file__).resolve().parents[2]
        guidance=selected_skill_content(root,'건물 앵커를 변경해줘')
        self.assertIn('map-asset-review', select_workflow_skills('건물 앵커를 변경해줘'))
        self.assertIn('HERMES_BUILDING_PROPOSAL',guidance)
        self.assertIn('저장을 명시적으로 확인',guidance)
        self.assertIn('자동 재저장하지 않는다',guidance)

    def test_gpu_memory_requests_include_handoff_guidance(self):
        root = Path(__file__).resolve().parents[2]
        for prompt in ('GPU 메모리를 확보해줘', 'VRAM이 부족해', '상주 모델을 내려줘'):
            with self.subTest(prompt=prompt):
                guidance = selected_skill_content(root, prompt)
                self.assertIn('generation-request', select_workflow_skills(prompt))
                self.assertIn('GPU 자원 관리는 스케줄러의 역할', guidance)
                self.assertIn('다른 프로세스를 종료하지 않는다', guidance)
                self.assertIn('재적재를 보장하지 않는다', guidance)

    def test_selection_and_combinations(self):
        self.assertEqual(select_workflow_skills('안녕하세요'), [])
        self.assertEqual(select_workflow_skills('기존 영상 결과 조회'), ['generation-result-lookup', 'generation-request'])
        self.assertEqual(select_workflow_skills('스프라이트 좌표 수정'), ['generator-development', 'map-asset-review'])
        self.assertNotIn('map-asset-review', select_workflow_skills('mapping'))

    def test_followup_uses_user_context_not_assistant_content(self):
        context = {'messages': [{'role': 'user', 'content': 'Kimodo 작업 결과'}, {'role': 'assistant', 'content': '스프라이트 수정'}]}
        selected = select_workflow_skills('그것을 확인해줘', context)
        self.assertIn('generation-result-lookup', selected)
        self.assertIn('history-operations', selected)
        self.assertNotIn('map-asset-review', selected)

    def test_bridge_requires_shared_command_to_be_encoded(self):
        import ast
        from workflow.maintenance.check_hermes_skills import shared_bridge_commands

        client = ast.parse("ACTIVE = 'active'\nUNUSED = 'unused'\nLEGACY = 'legacy'")
        server = ast.parse(
            "from .management_status_client import ACTIVE as command, UNUSED\n"
            "request = command.encode() + b'\\n'\n"
            "legacy = b'legacy\\n'"
        )
        self.assertEqual(shared_bridge_commands(client, server), {'active', 'legacy'})

    def test_skill_contracts(self):
        from workflow.maintenance.check_hermes_skills import check_skills, check_text
        self.assertEqual(check_skills(), [])
        for sample in ('read_hermes_missing', 'manager.py command kimodo missing',
                       'management-status.py missing', 'flux-source-status', 'Wan 2.2'):
            self.assertTrue(check_text(sample, set(), set()), sample)

    def test_models_and_reports(self):
        for term in ('FLUX', 'Wan', 'Wan22', 'Qwen 2.1'):
            self.assertEqual(select_workflow_skills(term), [], term)
        for term in ('MiniMax', '미니맥스', 'DWPose', 'Kimodo', 'Dasheng', 'TranslateGemma', 'Image'):
            self.assertIn('generation-request', select_workflow_skills(term), term)
        for prompt, expected in [('미니맥스 H3 영상 검수', ['report-minimax-h3-i2v']),
                                 ('MiniMax H3 이미지 보고서', ['report-minimax-h3-image']),
                                 ('MiniMax H3 이미지 생성', []),
                                 ('MiniMax H3 Ref2VA 영상 결과', []),
                                 ('MiniMax H3 I2V 참조 이미지 검수', ['report-minimax-h3-i2v']), ('이미지 보고서', [])]:
            self.assertEqual([n for n in select_workflow_skills(prompt) if n.startswith('report-')], expected, prompt)

    def test_image_conversation_carries_generation_and_result_guidance(self):
        root = Path(__file__).resolve().parents[2]
        context = {'messages': [{'role': 'user', 'content': 'MiniMax H3 캐릭터 이미지를 생성해줘'}]}
        selected = select_workflow_skills('결과를 확인해줘', context)
        self.assertIn('generation-request', selected)
        self.assertIn('generation-result-lookup', selected)
        guidance = selected_skill_content(root, '결과를 확인해줘', context)
        self.assertIn('report-minimax-h3-image', selected)
        self.assertIn('자동 연결되지', guidance)
        self.assertIn('image-source-status', guidance)
        self.assertIn('자동 재접수하지 않는다', guidance)

    def test_show_it_followup_selects_result_lookup_only_with_media_context(self):
        context={'messages':[{'role':'user','content':'MiniMax H3 캐릭터 이미지를 생성해줘'}]}
        self.assertIn('generation-result-lookup',select_workflow_skills('그거 보여줘',context))
        self.assertNotIn('generation-result-lookup',select_workflow_skills('그거 보여줘',{'messages':[{'role':'user','content':'코드를 수정해줘'}]}))
        self.assertNotIn('generation-result-lookup',select_workflow_skills('그거 보여줘',{'messages':[{'role':'assistant','content':'이미지 생성 완료'}]}))
        self.assertIn('generation-result-lookup',select_workflow_skills('이미지 보여줘'))
        unrelated={'messages':[{'role':'user','content':'MiniMax H3 이미지를 생성해줘'}, {'role':'user','content':'이제 코드 설명해줘'}]}
        self.assertNotIn('generation-result-lookup',select_workflow_skills('그거 보여줘',unrelated))

    def test_followup_never_selects_unregistered_skill(self):
        source=Path(__file__).resolve().parents[2] / SKILL_ROOT
        with tempfile.TemporaryDirectory() as directory:
            workspace=Path(directory); root=workspace/SKILL_ROOT; shutil.copytree(source,root)
            path=root/'registry.json'; registry=json.loads(path.read_text())
            registry['skills']=[row for row in registry['skills'] if row['name']!='generation-result-lookup']
            path.write_text(json.dumps(registry,ensure_ascii=False))
            context={'messages':[{'role':'user','content':'MiniMax H3 이미지를 생성해줘'}]}
            self.assertNotIn('generation-result-lookup',select_workflow_skills('그거 보여줘',context,workspace))

    def test_guidance_reads_only_selected_snapshot_files(self):
        root = Path(__file__).resolve().parents[2]
        guidance = selected_skill_content(root, '기존 작업 이력 조회')
        selected = select_workflow_skills('기존 작업 이력 조회', workspace=root)
        self.assertIn('history-operations', selected)
        self.assertNotIn('map-asset-review', selected)
        self.assertNotIn('generation-result-lookup', selected)
        self.assertTrue(guidance)

    def test_snapshot_registry_controls_selection_and_rejects_invalid_entries(self):
        source = Path(__file__).resolve().parents[2] / SKILL_ROOT
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            root = workspace / SKILL_ROOT
            shutil.copytree(source, root)
            registry_path = root / 'registry.json'
            registry = json.loads(registry_path.read_text())
            result_skill = next(item for item in registry['skills'] if item['name'] == 'generation-result-lookup')
            result_skill['terms'].append('새단어')
            registry_path.write_text(json.dumps(registry, ensure_ascii=False))
            self.assertEqual(select_workflow_skills('새단어', workspace=workspace), ['generation-result-lookup'])
            self.assertEqual(select_workflow_skills('새단어'), [])
            result_skill['name'] = '../outside'
            registry_path.write_text(json.dumps(registry))
            with self.assertRaises(ValueError):
                load_skill_registry(workspace)

    def test_duplicate_registration_and_symlink_are_rejected(self):
        source = Path(__file__).resolve().parents[2] / SKILL_ROOT
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            root = workspace / SKILL_ROOT
            shutil.copytree(source, root)
            registry_path = root / 'registry.json'
            registry = json.loads(registry_path.read_text())
            registry['skills'].append(registry['skills'][0])
            registry_path.write_text(json.dumps(registry))
            with self.assertRaises(ValueError):
                load_skill_registry(workspace)
            registry['skills'].pop()
            registry_path.write_text(json.dumps(registry))
            skill = root / registry['skills'][0]['name'] / 'SKILL.md'
            skill.unlink()
            skill.symlink_to(source / registry['skills'][0]['name'] / 'SKILL.md')
            with self.assertRaises(ValueError):
                load_skill_registry(workspace)


if __name__ == '__main__':
    unittest.main()
