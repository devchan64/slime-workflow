"""실행 중인 Hermes에 지시를 전달한다. 격리 작업자 안에서도 단독으로 불러올 수 있어야 한다."""
import re
import threading

LIVE_INSTRUCTION_ACCEPTED = 'accepted'
LIVE_INSTRUCTION_DELIVERING = 'delivering'
LIVE_INSTRUCTION_APPLIED = 'applied'
LIVE_INSTRUCTION_UNDELIVERED = 'undelivered'
LIVE_INSTRUCTION_PENDING = 'pending'
LIVE_INSTRUCTION_UNKNOWN = 'unknown'
STEER_INSTRUCTION_MODE = 'steer'
REDIRECT_INSTRUCTION_MODE = 'redirect'
USER_MESSAGE_ROLE = 'user'
STEER_TICKET_ATTRIBUTE = '_steer_ticket_fates'

_ID = re.compile(r'[A-Za-z0-9_-]{8,80}\Z')


def instruction_receipt_marker(current_request_id):
    return '[지시 접수 ID: ' + current_request_id + ']'


def user_message_contents(current_message_list):
    if not isinstance(current_message_list, list):
        return []
    return [
        current_message.get('content') for current_message in current_message_list
        if isinstance(current_message, dict) and current_message.get('role') == USER_MESSAGE_ROLE
    ]


def transcript_contains_instruction(user_message_texts, current_request_id):
    current_receipt_marker = instruction_receipt_marker(current_request_id)
    return any(
        isinstance(current_message_text, str) and current_receipt_marker in current_message_text
        for current_message_text in user_message_texts
    )


def instruction_delivery_state(current_delivery_result):
    """연결 오류는 거절로 확정하지 않는다. 명시적으로 수락된 요청만 전달 확인 대상으로 삼는다."""
    if current_delivery_result is True:
        return LIVE_INSTRUCTION_ACCEPTED
    if current_delivery_result == LIVE_INSTRUCTION_UNKNOWN:
        return LIVE_INSTRUCTION_UNKNOWN
    return LIVE_INSTRUCTION_UNDELIVERED


class LiveInstructionRuntime:
    def __init__(self, agent):
        self.agent = agent
        self.lock = threading.Lock()
        self.requests = {}
        self.closed = False

    def submit(self, request_id, mode, text):
        if not isinstance(request_id, str) or not _ID.fullmatch(request_id):
            raise ValueError('지시 접수 ID 형식 오류')
        if mode not in (STEER_INSTRUCTION_MODE, REDIRECT_INSTRUCTION_MODE) or not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise ValueError('지시 형식 오류')
        with self.lock:
            prior = self.requests.get(request_id)
            if prior:
                if (prior['mode'], prior['text']) != (mode, text):
                    raise ValueError('같은 접수 ID를 다른 지시에 사용할 수 없습니다.')
                return dict(prior)
            if self.closed:
                return {'request_id': request_id, 'state': LIVE_INSTRUCTION_UNDELIVERED}
            row = {'request_id': request_id, 'mode': mode, 'text': text, 'state': LIVE_INSTRUCTION_DELIVERING}
            self.requests[request_id] = row
        try:
            marked_text = text + '\n' + instruction_receipt_marker(request_id)
            accepted = (self.agent.steer(marked_text, ticket=request_id) if mode == STEER_INSTRUCTION_MODE
                        else self.agent.redirect(marked_text))
        except Exception:
            accepted = LIVE_INSTRUCTION_UNKNOWN
        with self.lock:
            # 응답이 돌아오기 전에 종료 처리가 끝났다면 확정된 상태를 보존한다.
            if row['state'] == LIVE_INSTRUCTION_DELIVERING:
                row['state'] = instruction_delivery_state(accepted)
            return dict(row)

    def observe(self, messages):
        transcript = user_message_contents(messages)
        with self.lock:
            for row in self.requests.values():
                if row['state'] == LIVE_INSTRUCTION_ACCEPTED and transcript_contains_instruction(transcript, row['request_id']):
                    row['state'] = LIVE_INSTRUCTION_APPLIED
            return [dict(row) for row in self.requests.values()]

    def close(self, result=None):
        messages = result.get('messages', []) if isinstance(result, dict) else []
        transcript = user_message_contents(messages)
        with self.lock:
            self.closed = True
            for row in self.requests.values():
                if row['state'] == LIVE_INSTRUCTION_ACCEPTED and row['mode'] == STEER_INSTRUCTION_MODE:
                    try:
                        fates = getattr(self.agent, STEER_TICKET_ATTRIBUTE, {})
                        consumed = fates.get(row['request_id']) is True
                        removed = self.agent.withdraw_steer(row['request_id'])
                        if removed:
                            row['state'] = LIVE_INSTRUCTION_UNDELIVERED
                        elif consumed:
                            row['state'] = LIVE_INSTRUCTION_APPLIED
                        else:
                            row['state'] = LIVE_INSTRUCTION_UNKNOWN
                    except Exception:
                        row['state'] = LIVE_INSTRUCTION_UNKNOWN
                elif row['state'] == LIVE_INSTRUCTION_ACCEPTED and row['mode'] == REDIRECT_INSTRUCTION_MODE:
                    row['state'] = LIVE_INSTRUCTION_APPLIED if transcript_contains_instruction(transcript, row['request_id']) else LIVE_INSTRUCTION_UNKNOWN
                elif row['state'] in (LIVE_INSTRUCTION_ACCEPTED, LIVE_INSTRUCTION_DELIVERING):
                    row['state'] = LIVE_INSTRUCTION_UNKNOWN
            return [dict(row) for row in self.requests.values()]
