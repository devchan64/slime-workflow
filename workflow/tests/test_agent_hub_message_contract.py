import unittest
from workflow.domains.agent_hub.message_contract import validate_message_body

REQUEST = '''[Agent Hub 협업 요청 v1]
작업 주체: Hermes
출처 화면: Hermes 대화
출처 세션 ID: 확인 불가
응답 대상·기대 결과: Codex의 의견
목적·내용: 검토 요청
관련 기록: 없음
확인 상태: 미수행'''

class MessageContractTest(unittest.TestCase):
    def test_valid_and_multiline(self):
        self.assertEqual(validate_message_body(REQUEST + '\n추가 내용')['작업 주체'], 'Hermes')
    def test_missing_empty_duplicate_and_invalid_actor(self):
        for body in (REQUEST.replace('출처 세션 ID: 확인 불가\n', ''), REQUEST.replace('목적·내용: 검토 요청', '목적·내용:'), REQUEST + '\n작업 주체: Codex', REQUEST.replace('작업 주체: Hermes', '작업 주체: unknown')):
            with self.subTest(body=body), self.assertRaises(ValueError): validate_message_body(body)
    def test_reply_requires_reference(self):
        reply = REQUEST.replace('협업 요청', '협업 답변')
        with self.assertRaises(ValueError): validate_message_body(reply)
        self.assertEqual(validate_message_body(reply.replace('관련 기록: 없음', '관련 기록: message:42'))['관련 기록'], 'message:42')

if __name__ == '__main__': unittest.main()
