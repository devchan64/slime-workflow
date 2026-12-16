"""Hermes 대화 세션의 로컬 기록과 중복 요청을 관리한다."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import uuid

from workflow.common.generation_records import write_record_atomically as _write_record_atomically

HERMES_SESSION_ROOT = Path(__file__).resolve().parents[3] / '.local/hermes-agent/sessions'
HERMES_SESSION_ID_PATTERN = re.compile(r'[0-9a-f]{32}')
HERMES_SESSION_REQUEST_PATTERN = re.compile(r'[A-Za-z0-9_-]{8,80}')
HERMES_SESSION_JOB_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')
HERMES_SESSION_MAX_MESSAGES = 200


def _write_session_claim_durably(path, record):
    """외부 실행 전에 선점 내용을 파일과 디렉터리에 동기화한다.

    교체 후 디렉터리 동기화가 실패하면 결과는 불확실하다. 호출자는 실패를
    전파하고 외부 실행을 시작하지 않아야 한다. 상위 디렉터리는 신뢰해야 한다.
    """
    path = Path(path)
    raw = (json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def write_record_atomically(path, record):
    """실행 경로가 기록된 세션은 이후 갱신에서도 선점 기록을 동기화한다."""
    messages = record.get('messages') if isinstance(record, dict) else None
    if isinstance(messages, list) and any(isinstance(item, dict) and 'execution_owner' in item for item in messages):
        return _write_session_claim_durably(path, record)
    return _write_record_atomically(path, record)


def title_from_first_request(text):
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    for line in lines:
        if line.startswith(("사용할 도구:", "사용할 생성기:")):
            continue
        subject = re.sub(r"\s*(?:해\s*주세요|해\s*줘|해주세요|해줘)[.!?。]*$", "", line).strip() or line
        return subject if len(subject) <= 48 else subject[:47].rstrip() + "…"
    return (lines[0].split(":", 1)[-1].strip()[:48] if lines else "") or "새 대화"


class HermesSessionStore:
    """작업 기록은 소유하지 않고 사용자 메시지와 작업 ID만 연결한다."""

    def __init__(self, session_storage_root=HERMES_SESSION_ROOT):
        self.session_storage_root = Path(session_storage_root)
        self.session_thread_lock = threading.RLock()

    def _form_path(self, session_id, form_id):
        self.resolve_session_record_path(session_id)
        if not isinstance(form_id, str) or not re.fullmatch(r'[a-f0-9]{32}', form_id):
            raise ValueError('폼 식별자 형식 오류')
        directory = self.session_storage_root / 'form-snapshots'
        if directory.is_symlink():
            raise ValueError('폼 저장 경로에 심볼릭 링크를 사용할 수 없습니다.')
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (session_id + '-' + form_id + '.json')
        if path.is_symlink():
            raise ValueError('폼 저장본은 심볼릭 링크일 수 없습니다.')
        return path

    def save_video_form(self, session_id, form_id, request, video_info):
        if not isinstance(request, dict) or not isinstance(video_info, (dict, type(None))):
            raise ValueError('폼 입력 형식 오류')
        if (not isinstance(request.get('images'), list) or len(request['images']) > 1
                or any(not isinstance(value, str) for value in request['images'])
                or not isinstance(request.get('pose_video'), str)
                or any(not isinstance(request.get(key), str) or len(request[key]) > 8000 for key in ('prompt', 'negative_prompt'))
                or any(type(request.get(key)) not in (int, float) for key in ('frames','steps','seed','flow_shift','guidance_scale','switch_ratio'))):
            raise ValueError('폼 필드 형식 오류')
        snapshot = {'request': request, 'video_info': video_info}
        raw = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        if len(raw) > 39000000:
            raise ValueError('폼 첨부를 포함해 39MB 이하여야 합니다.')
        digest = hashlib.sha256(raw).hexdigest()
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            path = self._form_path(session_id, form_id)
            previous = next((m for m in session['messages'] if m.get('form_id') == form_id), None)
            if previous:
                if previous.get('form_sha256') != digest:
                    raise ValueError('같은 폼 ID를 다른 입력에 사용할 수 없습니다.')
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise ValueError('저장된 폼을 확인할 수 없습니다.')
                return {'form_id': form_id, 'duplicate': True}
            if len(session['messages']) >= HERMES_SESSION_MAX_MESSAGES:
                raise ValueError('세션 메시지 한도에 도달했습니다.')
            # A deterministic snapshot can be safely rewritten after an interrupted append.
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError('동일 폼 ID의 저장본이 다릅니다.')
            if not path.exists():
                import os, tempfile
                fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.form-')
                try:
                    with os.fdopen(fd, 'wb') as stream:
                        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
                    os.replace(temp, path)
                finally:
                    if os.path.exists(temp): os.unlink(temp)
            now = datetime.now(timezone.utc).isoformat()
            if not session['messages']:
                session['title'] = 'Wan Fun Control 생성 폼'
            session['messages'].append({'id':form_id, 'role':'user', 'text':'Wan Fun Control 생성 폼', 'created_at':now, 'job_id':None, 'form_id':form_id, 'form_sha256':digest})
            session['updated_at'] = now
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return {'form_id': form_id, 'duplicate': False}

    def read_video_form(self, session_id, form_id):
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            message = next((m for m in session['messages'] if m.get('form_id') == form_id), None)
            if not message: raise ValueError('이 대화에서 폼을 찾을 수 없습니다.')
            path = self._form_path(session_id, form_id)
            if not path.is_file() or path.stat().st_size > 39000000: raise ValueError('폼 저장본을 읽을 수 없습니다.')
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != message.get('form_sha256'): raise ValueError('폼 저장본이 변경됐습니다.')
            return json.loads(raw)

    @contextmanager
    def hold_session_storage_lock(self):
        if self.session_storage_root.is_symlink():
            raise ValueError('세션 저장 경로에 심볼릭 링크를 사용할 수 없습니다.')
        self.session_storage_root.mkdir(parents=True, exist_ok=True)
        current_lock_path = self.session_storage_root / '.sessions.lock'
        if current_lock_path.is_symlink():
            raise ValueError('세션 잠금 경로에 심볼릭 링크를 사용할 수 없습니다.')
        with self.session_thread_lock, current_lock_path.open('a') as current_lock_stream:
            fcntl.flock(current_lock_stream, fcntl.LOCK_EX)
            yield

    def resolve_session_record_path(self, session_identifier_value):
        if not isinstance(session_identifier_value, str) or not HERMES_SESSION_ID_PATTERN.fullmatch(session_identifier_value):
            raise ValueError('세션 ID 형식 오류')
        current_record_path = self.session_storage_root / (session_identifier_value + '.json')
        if current_record_path.is_symlink():
            raise ValueError('세션 기록은 심볼릭 링크일 수 없습니다.')
        return current_record_path

    def read_session_record_locked(self, session_identifier_value, archived=False):
        current_record_path = self.resolve_session_record_path(session_identifier_value)
        if archived:
            current_record_path = current_record_path.with_suffix(".archived")
        if current_record_path.is_symlink() or not current_record_path.is_file():
            raise ValueError('세션을 찾을 수 없습니다.')
        current_session_record = json.loads(current_record_path.read_text(encoding='utf-8'))
        if not isinstance(current_session_record, dict) or current_session_record.get('version') != 1 or current_session_record.get('id') != session_identifier_value or not isinstance(current_session_record.get('messages'), list):
            raise ValueError('세션 기록 형식 오류')
        withdrawn = current_session_record.get('withdrawn_requests', [])
        if not isinstance(withdrawn, list) or any(not isinstance(item, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(item) for item in withdrawn):
            raise ValueError('철회 기록 형식 오류')
        if not current_session_record.get("title"):
            first = next((message["text"] for message in current_session_record["messages"]
                          if isinstance(message, dict) and isinstance(message.get("text"), str) and message["text"].strip()), "")
            current_session_record["title"] = title_from_first_request(first)
        return current_session_record

    def create_session_record(self, session_identifier_value=None):
        with self.hold_session_storage_lock():
            current_session_identifier = session_identifier_value if session_identifier_value is not None else uuid.uuid4().hex
            current_created_timestamp = datetime.now(timezone.utc).isoformat()
            current_session_record = {'version': 1, 'id': current_session_identifier, 'created_at': current_created_timestamp, 'updated_at': current_created_timestamp, 'messages': [], 'title': '새 대화', 'dflash_enabled': True}
            current_record_path = self.resolve_session_record_path(current_session_identifier)
            if current_record_path.with_suffix(".archived").exists():
                raise ValueError("보관된 세션입니다. 먼저 복원하세요.")
            try:
                current_record_path.lstat()
            except FileNotFoundError:
                pass
            else:
                return self.read_session_record_locked(current_session_identifier)
            write_record_atomically(current_record_path, current_session_record)
            return current_session_record

    def read_session_record(self, session_identifier_value):
        with self.hold_session_storage_lock():
            return self.read_session_record_locked(session_identifier_value)

    @staticmethod
    def _validate_official_binding(session_id, binding):
        from workflow.domains.hermes_agent.official_session_protocol import local_session_id
        if not isinstance(binding, dict) or type(binding.get('version')) is not int or binding.get('version') != 1:
            raise ValueError('공식 Hermes 연결 기록 형식 오류')
        expected_keys = {'version', 'request_id', 'state', 'profile_id', 'principal_id', 'snapshot_sha256', 'dispatch_state'}
        if binding.get('dispatch_state') not in ('not_started', 'sending'):
            raise ValueError('공식 Hermes 전송 상태 형식 오류')
        if not isinstance(binding.get('snapshot_sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', binding['snapshot_sha256']):
            raise ValueError('공식 Hermes 문맥 지문 형식 오류')
        expected_id = local_session_id(binding.get('profile_id'), binding.get('principal_id'),
                                       session_id, binding.get('request_id'))
        if binding.get('state') == 'pending' and set(binding) == expected_keys:
            return
        if (binding.get('state') == 'attached' and binding['dispatch_state'] == 'sending'
                and set(binding) == expected_keys | {'stored_session_id'}
                and binding['stored_session_id'] == expected_id):
            return
        raise ValueError('공식 Hermes 연결 기록 형식 오류')

    def begin_official_session_binding(self, session_id, request_id, profile_id, principal_id, *, read_job):
        """생성 호출 전에 연결 의도를 고정한다. 재조회는 전송 허가가 아니다."""
        from workflow.domains.hermes_agent.official_context_snapshot import prepare_context_snapshot, context_snapshot_digest
        if not callable(read_job):
            raise ValueError('기존 작업 조회가 필요합니다.')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            if session.get('independent_hermes_binding') is not None:
                raise ValueError('기존 독립 Hermes 연결의 종료와 이전을 먼저 확인하세요.')
            cancelled = session.get('official_binding_cancelled_requests', [])
            if (not isinstance(cancelled, list) or any(not isinstance(item, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(item) for item in cancelled)):
                raise ValueError('공식 Hermes 취소 기록 형식 오류')
            if request_id in cancelled:
                raise ValueError('이미 취소된 공식 Hermes 연결 요청입니다.')
            snapshot = prepare_context_snapshot(session, read_job)
            binding = {'version': 1, 'request_id': request_id, 'state': 'pending',
                       'profile_id': profile_id, 'principal_id': principal_id,
                       'snapshot_sha256': context_snapshot_digest(snapshot), 'dispatch_state': 'not_started'}
            self._validate_official_binding(session_id, binding)
            previous = session.get('official_hermes_binding')
            if previous is not None:
                self._validate_official_binding(session_id, previous)
                if any(previous[k] != binding[k] for k in ('request_id', 'profile_id', 'principal_id', 'snapshot_sha256')):
                    raise ValueError('이 대화의 공식 Hermes 연결 접수가 다릅니다.')
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return dict(previous, duplicate=True)
            session['official_hermes_binding'] = binding
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return dict(binding, duplicate=False)

    def mark_official_session_sending(self, session_id, request_id, *, read_job):
        """서버 호출 전에 한 번 기록한다. 중복 반환은 재전송 허가가 아니다."""
        from workflow.domains.hermes_agent.official_context_snapshot import prepare_context_snapshot, context_snapshot_digest
        if not callable(read_job):
            raise ValueError('기존 작업 조회가 필요합니다.')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            binding = session.get('official_hermes_binding')
            self._validate_official_binding(session_id, binding)
            if binding['request_id'] != request_id or binding['state'] != 'pending':
                raise ValueError('공식 Hermes 전송 대상이 다릅니다.')
            if context_snapshot_digest(prepare_context_snapshot(session, read_job)) != binding['snapshot_sha256']:
                raise ValueError('기존 대화 또는 작업 응답이 변경되었습니다.')
            if binding['dispatch_state'] == 'sending':
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return {'state': 'sending', 'duplicate': True}
            binding['dispatch_state'] = 'sending'
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return {'state': 'sending', 'duplicate': False}

    def cancel_official_session_prepared(self, session_id, request_id):
        """아직 전송 표시가 없는 연결만 철회하고 동일 요청 ID의 재사용을 막는다."""
        if not isinstance(request_id, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(request_id):
            raise ValueError('접수 식별자 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            binding = session.get('official_hermes_binding')
            cancelled = session.get('official_binding_cancelled_requests', [])
            if (not isinstance(cancelled, list)
                    or any(not isinstance(item, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(item) for item in cancelled)):
                raise ValueError('공식 Hermes 취소 기록 형식 오류')
            if binding is None and request_id in cancelled:
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return {'state': 'cancelled', 'duplicate': True}
            self._validate_official_binding(session_id, binding)
            if (binding['request_id'] != request_id or binding['state'] != 'pending'
                    or binding['dispatch_state'] != 'not_started'):
                raise ValueError('전송됐거나 상태를 확인해야 하는 연결은 취소할 수 없습니다.')
            cancelled = session.setdefault('official_binding_cancelled_requests', [])
            if len(cancelled) >= HERMES_SESSION_MAX_MESSAGES or request_id in cancelled:
                raise ValueError('공식 Hermes 취소 기록을 안전하게 저장할 수 없습니다.')
            cancelled.append(request_id)
            del session['official_hermes_binding']
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return {'state': 'cancelled', 'duplicate': False}

    def begin_official_turn(self, session_id, request_id, text, *, profile_id, principal_id):
        """공식 제출 전에 본문과 소유자를 기록한다. 중복은 전송 허가가 아니다."""
        from workflow.domains.hermes_agent.official_session_protocol import submit_params
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            binding = session.get('official_hermes_binding')
            self._validate_official_binding(session_id, binding)
            if (binding['state'] != 'attached' or binding['profile_id'] != profile_id
                    or binding['principal_id'] != principal_id):
                raise ValueError('공식 Hermes 대화 소유자를 확인할 수 없습니다.')
            withdrawn = session.get('withdrawn_requests', [])
            queue = session.get('chat_queue', [])
            if (not isinstance(withdrawn, list) or any(not isinstance(item, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(item) for item in withdrawn)
                    or not isinstance(queue, list) or any(not isinstance(item, dict) for item in queue)):
                raise ValueError('기존 대화 요청 기록 형식 오류')
            if request_id in withdrawn or any(item.get('request_id') == request_id for item in queue):
                raise ValueError('철회되었거나 기존 대기열에서 사용한 요청 ID입니다.')
            if any(item.get('state') != 'cancelled' for item in queue):
                raise ValueError('기존 대기열 작업의 종료와 전환을 먼저 확인하세요.')
            params = submit_params(session_id, request_id, binding['stored_session_id'], text)
            rows = session['messages']
            if any(not isinstance(row, dict) for row in rows):
                raise ValueError('기존 대화 메시지를 확인할 수 없습니다.')
            existing = [row for row in rows if row.get('request_id') == request_id]
            if existing:
                row = existing[0]
                if (len(existing) != 1 or row.get('execution_owner') != 'official' or row.get('text') != text
                        or not isinstance(row.get('official_turn'), dict)
                        or row['official_turn'].get('submission_id') != params['submission_id']):
                    raise ValueError('같은 요청 ID의 내용 또는 실행 경로가 다릅니다.')
                turn = row['official_turn']
                if ((turn.get('state') in ('prepared', 'sending') and set(turn) != {'state', 'submission_id'})
                        or (turn.get('state') == 'received' and set(turn) != {'state', 'submission_id', 'admission_id',
                            'receipt_status', 'outcome', 'sequence', 'authority_epoch', 'execution_generation'})
                        or turn.get('state') not in ('prepared', 'sending', 'received')):
                    raise ValueError('공식 대화 접수 기록 형식 오류')
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return {'state':row['official_turn'].get('state'), 'duplicate':True}
            if any(row.get('execution_owner') == 'official' for row in rows):
                raise ValueError('이전 공식 대화의 종료와 결과를 먼저 확인하세요.')
            if len(rows) >= HERMES_SESSION_MAX_MESSAGES:
                raise ValueError('세션 메시지 한도에 도달했습니다.')
            created = datetime.now(timezone.utc).isoformat()
            rows.append({'id':uuid.uuid4().hex, 'request_id':request_id, 'role':'user', 'text':text,
                         'created_at':created, 'job_id':None, 'execution_prompt':text, 'verification_modules':[],
                         'context_truncated':False, 'execution_owner':'official',
                         'official_prompt_sha256':hashlib.sha256(text.encode('utf-8')).hexdigest(),
                         'official_turn':{'state':'prepared', 'submission_id':params['submission_id']}})
            if len(rows) == 1:
                session['title'] = title_from_first_request(text)
            session['updated_at'] = created
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return {'state':'prepared', 'duplicate':False}

    def mark_official_turn_sending(self, session_id, request_id):
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            rows = [row for row in session['messages'] if isinstance(row, dict) and row.get('request_id') == request_id]
            if len(rows) != 1 or rows[0].get('execution_owner') != 'official':
                raise ValueError('공식 대화 접수 기록을 확인할 수 없습니다.')
            turn = rows[0].get('official_turn')
            if not isinstance(turn, dict) or set(turn) != {'state', 'submission_id'} or turn['state'] not in ('prepared', 'sending'):
                raise ValueError('공식 대화 전송 상태를 확인할 수 없습니다.')
            duplicate = turn['state'] == 'sending'
            turn['state'] = 'sending'
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return {'state':'sending', 'duplicate':duplicate}

    def record_official_turn_receipt(self, session_id, request_id, receipt):
        """검증된 공식 접수만 기록한다. 접수·종료 응답은 자원 정리의 증거가 아니다."""
        from workflow.domains.hermes_agent.official_session_protocol import OfficialReceipt
        if not isinstance(receipt, OfficialReceipt):
            raise ValueError('공식 접수 응답 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            binding = session.get('official_hermes_binding')
            self._validate_official_binding(session_id, binding)
            if (binding['state'] != 'attached' or receipt.profile_id != binding['profile_id']
                    or receipt.session_id != binding['stored_session_id']):
                raise ValueError('공식 접수와 대화 연결이 다릅니다.')
            rows = [row for row in session['messages'] if isinstance(row, dict) and row.get('request_id') == request_id]
            if len(rows) != 1 or rows[0].get('execution_owner') != 'official':
                raise ValueError('공식 대화 접수 기록을 확인할 수 없습니다.')
            turn = rows[0].get('official_turn')
            recorded = {'admission_id':receipt.admission_id, 'receipt_status':receipt.status,
                        'outcome':receipt.outcome, 'sequence':receipt.sequence, 'authority_epoch':receipt.authority_epoch,
                        'execution_generation':receipt.execution_generation}
            if isinstance(turn, dict) and turn.get('state') == 'received':
                if set(turn) != {'state', 'submission_id', *recorded} or any(turn[k] != v for k, v in recorded.items()):
                    raise ValueError('기존 공식 접수 응답이 다릅니다.')
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return {'state':'received', 'receipt_status':receipt.status, 'duplicate':True}
            if not isinstance(turn, dict) or turn.get('state') != 'sending' or set(turn) != {'state', 'submission_id'}:
                raise ValueError('공식 대화 전송 기록을 확인할 수 없습니다.')
            turn.update(state='received', **recorded)
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return {'state':'received', 'receipt_status':receipt.status, 'duplicate':False}

    def record_official_answer(self, session_id, request_id, receipt, text):
        """호출자가 검증한 완료 접수의 답변을 한 번 기록한다. 작업 정리는 판정하지 않는다."""
        from workflow.domains.hermes_agent.official_session_protocol import OfficialReceipt
        if (not isinstance(receipt, OfficialReceipt) or receipt.status != 'terminal' or receipt.outcome != 'completed'
                or not isinstance(text, str) or not text.strip() or len(text) > 12000):
            raise ValueError('공식 완료 접수 또는 답변 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            binding = session.get('official_hermes_binding')
            self._validate_official_binding(session_id, binding)
            if (binding['state'] != 'attached' or receipt.profile_id != binding['profile_id']
                    or receipt.session_id != binding['stored_session_id']):
                raise ValueError('공식 완료 접수와 대화 연결이 다릅니다.')
            rows = [row for row in session['messages'] if isinstance(row, dict) and row.get('request_id') == request_id]
            if len(rows) != 1 or rows[0].get('execution_owner') != 'official':
                raise ValueError('공식 대화 접수를 확인할 수 없습니다.')
            turn = rows[0].get('official_turn')
            if (not isinstance(turn, dict) or turn.get('state') != 'received'
                    or turn.get('admission_id') != receipt.admission_id or turn.get('sequence') != receipt.sequence
                    or turn.get('authority_epoch') != receipt.authority_epoch
                    or (turn.get('execution_generation') is not None
                        and turn['execution_generation'] != receipt.execution_generation)):
                raise ValueError('공식 완료 접수의 식별자가 다릅니다.')
            identity = {'admission_id':receipt.admission_id, 'sequence':receipt.sequence,
                        'session_id':receipt.session_id, 'authority_epoch':receipt.authority_epoch}
            notice_id = 'official_' + hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:32]
            notices = [row for row in session['messages'] if isinstance(row, dict) and row.get('request_id') == notice_id]
            if notices:
                if (len(notices) != 1 or notices[0].get('official_hermes_result') != identity
                        or notices[0].get('text') != text or notices[0].get('result_notice') is not True):
                    raise ValueError('기존 공식 답변 기록이 다릅니다.')
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return {'state':'recorded', 'duplicate':True, 'restart_safe':False}
            if len(session['messages']) >= HERMES_SESSION_MAX_MESSAGES:
                raise ValueError('세션 메시지 한도에 도달했습니다.')
            created = datetime.now(timezone.utc).isoformat()
            session['messages'].append({'id':uuid.uuid4().hex, 'request_id':notice_id, 'role':'assistant', 'text':text,
                                        'created_at':created, 'job_id':None, 'result_notice':True,
                                        'official_hermes_result':identity})
            session['updated_at'] = created
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return {'state':'recorded', 'duplicate':False, 'restart_safe':False}

    def attach_official_session(self, session_id, request_id, stored_session_id, *, read_job):
        """호출자가 인증한 서버 응답을 연결한다. 이력 이관과 작업 종료 판정은 하지 않는다."""
        from workflow.domains.hermes_agent.official_context_snapshot import prepare_context_snapshot, context_snapshot_digest
        if not callable(read_job):
            raise ValueError('기존 작업 조회가 필요합니다.')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            if session.get('independent_hermes_binding') is not None:
                raise ValueError('기존 독립 Hermes 연결의 종료와 이전을 먼저 확인하세요.')
            previous = session.get('official_hermes_binding')
            self._validate_official_binding(session_id, previous)
            if previous['request_id'] != request_id:
                raise ValueError('공식 Hermes 연결 접수 ID가 다릅니다.')
            if previous['dispatch_state'] != 'sending':
                raise ValueError('공식 Hermes 전송 기록이 없습니다.')
            if context_snapshot_digest(prepare_context_snapshot(session, read_job)) != previous['snapshot_sha256']:
                raise ValueError('기존 대화 또는 작업 응답이 변경되었습니다.')
            binding = {**previous, 'state': 'attached', 'stored_session_id': stored_session_id}
            self._validate_official_binding(session_id, binding)
            for path in self.session_storage_root.iterdir():
                if path.suffix not in ('.json', '.archived') or not HERMES_SESSION_ID_PATTERN.fullmatch(path.stem):
                    continue
                if path.stem == session_id and path.suffix == '.json':
                    continue
                try:
                    other = self.read_session_record_locked(path.stem, archived=path.suffix == '.archived')
                    other_binding = other.get('official_hermes_binding')
                    if other_binding is not None:
                        self._validate_official_binding(path.stem, other_binding)
                        if other_binding.get('stored_session_id') == stored_session_id:
                            raise ValueError('공식 Hermes 세션이 다른 대화에 이미 연결되었습니다.')
                except (OSError, UnicodeError, json.JSONDecodeError) as error:
                    raise ValueError('다른 대화의 공식 Hermes 연결을 확인할 수 없습니다.') from error
            if previous['state'] == 'attached':
                if previous != binding:
                    raise ValueError('이미 연결된 공식 Hermes 세션이 다릅니다.')
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return dict(binding, duplicate=True)
            session['official_hermes_binding'] = binding
            _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
            return dict(binding, duplicate=False)

    def begin_independent_session_binding(self, session_id, request_id):
        """서버 생성 호출 전에 접수 ID를 기록한다. 재호출은 재전송 허가가 아니다."""
        if not isinstance(request_id, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(request_id):
            raise ValueError('접수 식별자 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            if session.get('official_hermes_binding') is not None:
                raise ValueError('공식 Hermes 연결의 종료와 이전을 먼저 확인하세요.')
            binding = session.get('independent_hermes_binding')
            if binding is not None:
                self._validate_independent_binding(binding)
                if binding['request_id'] != request_id:
                    raise ValueError('이 대화에는 이미 독립 Hermes 연결 접수가 있습니다.')
                return dict(binding, duplicate=True)
            binding = {'version': 1, 'request_id': request_id, 'state': 'pending'}
            session['independent_hermes_binding'] = binding
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return dict(binding, duplicate=False)

    @staticmethod
    def _validate_independent_binding(binding):
        if (not isinstance(binding, dict) or type(binding.get('version')) is not int
                or binding['version'] != 1 or not isinstance(binding.get('request_id'), str)
                or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(binding['request_id'])):
            raise ValueError('독립 Hermes 연결 기록 형식 오류')
        if binding.get('state') == 'pending' and set(binding) == {'version', 'request_id', 'state'}:
            return
        if (binding.get('state') == 'attached'
                and set(binding) == {'version', 'request_id', 'state', 'stored_session_id'}
                and isinstance(binding['stored_session_id'], str)
                and re.fullmatch(r'\d{8}_\d{6}_[0-9a-f]{6}', binding['stored_session_id'])):
            return
        raise ValueError('독립 Hermes 연결 기록 형식 오류')

    def attach_independent_session(self, session_id, request_id, stored_session_id):
        """확인된 서버 응답만 기록한다. 저장 ID가 실제 영속화됐다는 뜻은 아니다."""
        binding = {'version': 1, 'request_id': request_id, 'state': 'attached',
                   'stored_session_id': stored_session_id}
        self._validate_independent_binding(binding)
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            previous = session.get('independent_hermes_binding')
            self._validate_independent_binding(previous)
            if previous['request_id'] != request_id:
                raise ValueError('독립 Hermes 연결 접수 ID가 다릅니다.')
            # 보관된 대화도 소유권을 유지한다. 손상된 대화를 무시하면 다른
            # 사용자의 서버 대화에 잘못 연결될 수 있으므로 확인 불가는 거절한다.
            for path in self.session_storage_root.iterdir():
                if path.suffix not in ('.json', '.archived') or not HERMES_SESSION_ID_PATTERN.fullmatch(path.stem):
                    continue
                if path.stem == session_id and path.suffix == '.json':
                    continue
                try:
                    other = self.read_session_record_locked(path.stem, archived=path.suffix == '.archived')
                    other_binding = other.get('independent_hermes_binding')
                    if other_binding is not None:
                        self._validate_independent_binding(other_binding)
                        if other_binding.get('stored_session_id') == stored_session_id:
                            raise ValueError('독립 Hermes 세션이 다른 대화에 이미 연결되었습니다.')
                except (OSError, UnicodeError, json.JSONDecodeError) as error:
                    raise ValueError('다른 대화의 독립 Hermes 연결을 확인할 수 없습니다.') from error
            if previous['state'] == 'attached':
                if previous != binding:
                    raise ValueError('이미 연결된 독립 Hermes 세션이 다릅니다.')
                return dict(binding, duplicate=True)
            session['independent_hermes_binding'] = binding
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return dict(binding, duplicate=False)

    def withdraw_unsubmitted_request(self, session_id, request_id):
        """미접수 요청만 철회하고 같은 ID의 늦은 접수를 막는다."""
        if not isinstance(request_id, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(request_id):
            raise ValueError('접수 식별자 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            queue = session.get('chat_queue', [])
            withdrawn = session.get('withdrawn_requests', [])
            if (not isinstance(queue, list) or any(not isinstance(row, dict) for row in queue)
                    or not isinstance(withdrawn, list) or any(not isinstance(item, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(item) for item in withdrawn)):
                raise ValueError('요청 기록 형식 오류')
            if any(row.get('request_id') == request_id for row in session['messages'] + queue):
                return {'session_id':session_id, 'request_id':request_id, 'state':'accepted'}
            if request_id not in withdrawn:
                if len(withdrawn) >= 1000:
                    raise ValueError('철회 기록 한도에 도달했습니다.')
                session['withdrawn_requests'] = [*withdrawn, request_id]
                write_record_atomically(self.resolve_session_record_path(session_id), session)
            return {'session_id':session_id, 'request_id':request_id, 'state':'withdrawn'}

    def commit_context_checkpoint(self, session_identifier_value, checkpoint, expected_checkpoint):
        """압축 중 원문이 바뀌면 결과를 적용하지 않는다. 뒤에 추가된 메시지는 유지한다."""
        from workflow.domains.hermes_agent.context_checkpoint import validate_context_checkpoint
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_identifier_value)
            validate_context_checkpoint(checkpoint, session['messages'])
            previous = session.get('context_checkpoint')
            if previous != expected_checkpoint:
                raise ValueError('압축 결과가 변경되었습니다. 다시 조회하세요.')
            if previous and previous.get('count', 0) > checkpoint['count']:
                raise ValueError('더 새로운 압축 결과가 이미 적용되었습니다.')
            session['context_checkpoint'] = checkpoint
            session['updated_at'] = datetime.now(timezone.utc).isoformat()
            write_record_atomically(self.resolve_session_record_path(session_identifier_value), session)
            return checkpoint

    def set_context_automatic(self, session_identifier_value, enabled):
        if type(enabled) is not bool:
            raise ValueError('자동 대화 정리 설정은 참 또는 거짓이어야 합니다.')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_identifier_value)
            session['context_automatic'] = enabled
            session['updated_at'] = datetime.now(timezone.utc).isoformat()
            write_record_atomically(self.resolve_session_record_path(session_identifier_value), session)
            return {'session_id': session_identifier_value, 'enabled': enabled}

    def set_dflash(self, session_id, enabled):
        if type(enabled) is not bool:
            raise ValueError('DFlash2 설정값 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            session['dflash_enabled'] = enabled
            write_record_atomically(self.resolve_session_record_path(session_id), session)
        return {'session_id': session_id, 'enabled': enabled}

    def set_context_threshold(self, session_id, threshold):
        if threshold is not None and (type(threshold) is not int or threshold not in (8000,16000,24000,32000,54400)):
            raise ValueError('지원하지 않는 대화 정리 기준입니다.')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            if threshold is None: session.pop('context_threshold', None)
            else: session['context_threshold'] = threshold
            session['updated_at'] = datetime.now(timezone.utc).isoformat()
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return {'session_id':session_id, 'threshold':threshold}

    def begin_context_operation(self, session_id, request_id, execution_context):
        if not isinstance(request_id, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(request_id):
            raise ValueError('대화 정리 접수 식별자 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            previous = session.get('context_operation')
            if previous and previous.get('request_id') == request_id:
                return previous
            from workflow.domains.hermes_agent.context_checkpoint import context_prefix_digest
            if context_prefix_digest(session['messages'], len(session['messages'])) != execution_context['digest'] or session.get('context_checkpoint') != execution_context['expected_checkpoint']:
                raise ValueError('대화가 변경되었습니다. 다시 정리해 주세요.')
            operation = {'request_id': request_id, 'job_id': None, 'execution_context': execution_context}
            session['context_operation'] = operation
            session['updated_at'] = datetime.now(timezone.utc).isoformat()
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return operation

    def attach_context_job(self, session_id, request_id, job_id):
        if not isinstance(job_id, str) or not HERMES_SESSION_JOB_PATTERN.fullmatch(job_id):
            raise ValueError('대화 정리 작업 ID 형식 오류')
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            operation = session.get('context_operation')
            if not operation or operation.get('request_id') != request_id or operation.get('job_id') not in (None, job_id):
                raise ValueError('대화 정리 접수가 변경되었습니다.')
            operation['job_id'] = job_id
            session['updated_at'] = datetime.now(timezone.utc).isoformat()
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return operation

    def change_session_lifecycle(self, session_id, operation, expected_update):
        with self.hold_session_storage_lock():
            active = self.resolve_session_record_path(session_id)
            archive = active.with_suffix(".archived")
            record = self.read_session_record_locked(session_id, archived=operation != "archive")
            if record["updated_at"] != expected_update:
                raise ValueError("세션이 변경되었습니다. 목록을 다시 조회하세요.")
            if any(message.get("job_id") is None and not message.get("form_id") and not message.get("result_notice") for message in record["messages"]):
                raise ValueError("접수 확인 중인 메시지가 있습니다. 세션에서 접수 결과를 먼저 확인하세요.")
            if operation == "delete":
                archive.unlink()
                for message in record['messages']:
                    if message.get('form_id'):
                        self._form_path(session_id, message['form_id']).unlink(missing_ok=True)
            elif operation in ("archive", "restore"):
                source, destination = (active, archive) if operation == "archive" else (archive, active)
                if destination.exists() or destination.is_symlink():
                    raise ValueError("대상 세션 기록이 이미 있습니다.")
                record["updated_at"] = datetime.now(timezone.utc).isoformat()
                write_record_atomically(source, record)
                source.rename(destination)
            else:
                raise ValueError("지원하지 않는 세션 작업입니다.")
            return {"session_id": session_id, "operation": operation}

    def list_session_records(self, current_page_request=None, archived=False):
        if current_page_request is not None and (not isinstance(current_page_request,dict) or set(current_page_request)-{'offset','limit','snapshot','query'}):
            raise ValueError('세션 목록 조회 필드 오류')
        current_query_value=(current_page_request or {}).get('query','')
        if not isinstance(current_query_value,str) or len(current_query_value)>100 or any(ord(char)<32 for char in current_query_value):
            raise ValueError('세션 목록 검색 조건 오류')
        current_query_value=current_query_value.strip().casefold()
        with self.hold_session_storage_lock():
            current_session_summaries = []
            current_unreadable_identifiers = []
            for current_record_path in self.session_storage_root.glob('*.archived' if archived else '*.json'):
                current_session_identifier = current_record_path.stem
                if not HERMES_SESSION_ID_PATTERN.fullmatch(current_session_identifier):
                    continue
                try:
                    current_session_record = self.read_session_record_locked(current_session_identifier, archived=archived)
                    current_message_records=current_session_record['messages']
                    if not isinstance(current_session_record.get('created_at'),str) or not isinstance(current_session_record.get('updated_at'),str) or any(not isinstance(item,dict) or not isinstance(item.get('text'),str) for item in current_message_records):
                        raise ValueError('세션 지시 기록 오류')
                except (OSError,ValueError,TypeError,UnicodeError):
                    current_unreadable_identifiers.append(current_session_identifier)
                    continue
                if current_query_value and current_query_value not in current_session_identifier and current_query_value not in current_session_record['title'].casefold() and not any(current_query_value in item['text'].casefold() for item in current_message_records):continue
                current_session_summaries.append({'id': current_session_identifier, 'title': current_session_record['title'], 'created_at': current_session_record['created_at'], 'updated_at': current_session_record['updated_at'], 'message_count': len(current_message_records)})
            current_unreadable_identifiers.sort()
            current_session_summaries.sort(key=lambda current_session_record: (current_session_record['updated_at'], current_session_record['id']), reverse=True)
            if not current_page_request:
                return {'sessions': current_session_summaries[:100], 'truncated': len(current_session_summaries) > 100, 'unreadable_count':len(current_unreadable_identifiers)}
            current_offset_value=current_page_request.get('offset',0)
            current_limit_value=current_page_request.get('limit',30)
            if type(current_offset_value) is not int or current_offset_value<0 or type(current_limit_value) is not int or not 1<=current_limit_value<=30:
                raise ValueError('세션 목록 검색 조건 오류')
            current_matching_summaries=current_session_summaries
            current_snapshot_value=hashlib.sha256(json.dumps({'query':current_query_value,'sessions':current_matching_summaries,'unreadable':current_unreadable_identifiers},sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()
            if (current_offset_value>0 and current_page_request.get('snapshot')!=current_snapshot_value) or ('snapshot' in current_page_request and current_page_request['snapshot']!=current_snapshot_value):
                raise ValueError('세션 목록이 변경됐습니다. 처음부터 다시 조회하세요.')
            current_page_values=current_matching_summaries[current_offset_value:current_offset_value+current_limit_value]
            if current_query_value and not archived:
                # 검색 응답에 첫 요청 원문에서 파생한 제목이 포함되지 않도록 한다.
                current_page_values = [{key: value for key, value in row.items() if key != "title"}
                                       for row in current_page_values]
            current_next_offset=current_offset_value+len(current_page_values)
            return {'sessions':current_page_values,'offset':current_offset_value,'next_offset':current_next_offset if current_next_offset<len(current_matching_summaries) else None,'total':len(current_matching_summaries),'snapshot':current_snapshot_value,'unreadable_count':len(current_unreadable_identifiers)}

    def append_session_request(self, session_identifier_value, request_identifier_value, request_message_text, execution_prompt_text=None, verification_module_names=None, context_truncated=False, execution_context=None, model_profile=None, *, report_job_id=None, result_notice=False, execution_owner='legacy'):
        if not isinstance(request_identifier_value, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(request_identifier_value):
            raise ValueError('접수 식별자 형식 오류')
        if not isinstance(request_message_text, str) or not request_message_text.strip() or len(request_message_text) > 12000:
            raise ValueError('메시지는 1~12000자여야 합니다.')
        if report_job_id is not None and not HERMES_SESSION_JOB_PATTERN.fullmatch(report_job_id):
            raise ValueError('보고서 작업 ID 형식 오류')
        if execution_owner not in ('legacy', 'independent') or (execution_owner == 'independent' and (result_notice or report_job_id is not None)):
            raise ValueError('Hermes 요청 실행 경로 형식 오류')
        if execution_owner == 'independent' and execution_prompt_text not in (None, request_message_text):
            raise ValueError('독립 Hermes 제출 본문이 다릅니다.')
        with self.hold_session_storage_lock():
            current_session_record = self.read_session_record_locked(session_identifier_value)
            if not result_notice and current_session_record.get('official_hermes_binding') is not None:
                raise ValueError('공식 Hermes 전환 중에는 기존 경로에 새 대화를 접수할 수 없습니다.')
            if request_identifier_value in current_session_record.get('withdrawn_requests', []):
                raise ValueError('철회된 대화 요청입니다.')
            if execution_owner == 'independent':
                binding = current_session_record.get('independent_hermes_binding')
                self._validate_independent_binding(binding)
                if binding['state'] != 'attached':
                    raise ValueError('독립 Hermes 세션 연결이 확인되지 않았습니다.')
                queue = current_session_record.get('chat_queue', [])
                if not isinstance(queue, list) or any(not isinstance(item, dict) for item in queue):
                    raise ValueError('대화 대기열 기록 형식 오류')
                if any(item.get('request_id') == request_identifier_value for item in queue):
                    raise ValueError('기존 대기열에 등록된 요청입니다.')
                if any(item.get('state') != 'cancelled' for item in queue):
                    raise ValueError('이 대화에 기존 실행 경로의 작업 또는 미확인 대기열이 있습니다.')
                if any(not isinstance(item, dict) or item.get('role') not in ('user', 'assistant')
                       for item in current_session_record['messages']):
                    raise ValueError('기존 대화 메시지를 확인할 수 없습니다.')
                if any(item.get('role') == 'user' and not item.get('form_id')
                       and item.get('execution_owner', 'legacy') != 'independent'
                       for item in current_session_record['messages']):
                    raise ValueError('기존 작업별 대화의 종료와 전환을 먼저 확인해야 합니다.')
            elif not result_notice:
                if any(not isinstance(item, dict) for item in current_session_record['messages']):
                    raise ValueError('기존 대화 메시지를 확인할 수 없습니다.')
                if any(item.get('role') == 'user' and item.get('execution_owner') == 'independent'
                       for item in current_session_record['messages']):
                    raise ValueError('독립 Hermes 대화의 종료와 전환을 먼저 확인해야 합니다.')
            for current_message_record in current_session_record['messages']:
                if current_message_record.get('request_id') == request_identifier_value:
                    owner = current_message_record.get('execution_owner', 'legacy')
                    if owner != execution_owner:
                        raise ValueError('같은 요청은 다른 Hermes 실행 경로에서 처리할 수 없습니다.')
                    if current_message_record.get('text') != request_message_text or current_message_record.get('verification_modules', []) != (verification_module_names or []) or current_message_record.get('model_profile') != model_profile:
                        raise ValueError('같은 접수 식별자를 다른 메시지에 사용할 수 없습니다.')
                    if (execution_owner == 'independent' and
                            (current_message_record.get('execution_prompt') != request_message_text
                             or current_message_record.get('job_id') is not None)):
                        raise ValueError('독립 Hermes 요청의 기존 제출 기록이 다릅니다.')
                    if report_job_id is not None and current_message_record.get('report_job_id') != report_job_id:
                        raise ValueError('보고서 작업이 기존 메시지와 일치하지 않습니다.')
                    if not result_notice:
                        if 'execution_owner' not in current_message_record:
                            current_message_record['execution_owner'] = 'legacy'
                            current_session_record['updated_at'] = datetime.now(timezone.utc).isoformat()
                        # 이전 시도에서 교체 뒤 디렉터리 동기화가 실패했을 수 있다.
                        _write_session_claim_durably(self.resolve_session_record_path(session_identifier_value), current_session_record)
                    return {'message': current_message_record, 'duplicate': True}
            if len(current_session_record['messages']) >= HERMES_SESSION_MAX_MESSAGES:
                raise ValueError('세션 메시지 한도에 도달했습니다. 새 세션을 시작하세요.')
            current_created_timestamp = datetime.now(timezone.utc).isoformat()
            current_message_record = {'id': uuid.uuid4().hex, 'request_id': request_identifier_value, 'role': 'user', 'text': request_message_text, 'created_at': current_created_timestamp, 'job_id': None, 'execution_prompt': execution_prompt_text if execution_prompt_text is not None else request_message_text, 'verification_modules': verification_module_names or [], 'context_truncated': context_truncated}
            if result_notice:
                current_message_record.update(role="assistant", result_notice=True)
            else:
                current_message_record['execution_owner'] = execution_owner
            if report_job_id is not None:
                current_message_record.update(job_id=report_job_id, report_job_id=report_job_id)
            if model_profile is not None:
                current_message_record['model_profile'] = model_profile
            if execution_context is not None:
                current_message_record['execution_context'] = execution_context
            if not current_session_record['messages']:
                current_session_record['title'] = title_from_first_request(request_message_text)
            current_session_record['messages'].append(current_message_record)
            current_session_record['updated_at'] = current_created_timestamp
            if result_notice:
                write_record_atomically(self.resolve_session_record_path(session_identifier_value), current_session_record)
            else:
                _write_session_claim_durably(self.resolve_session_record_path(session_identifier_value), current_session_record)
            return {'message': current_message_record, 'duplicate': False}

    def append_result_notice(self, session, identifier, text):
        return self.append_session_request(session, identifier, text, result_notice=True)

    def record_independent_answer(self, session_id, request_id, stored_session_id, runtime_session_id,
                                  epoch, seq, fingerprint, text):
        """검증된 답변을 기존 대화에 멱등 기록한다. 실행 종료를 판정하지 않는다.

        호출자가 서버 제출·완료 이벤트를 먼저 대조해야 한다.
        """
        if (not isinstance(request_id, str) or not HERMES_SESSION_REQUEST_PATTERN.fullmatch(request_id)
                or not isinstance(runtime_session_id, str) or not re.fullmatch(r'[0-9a-f]{8}', runtime_session_id)
                or not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch)
                or type(seq) is not int or seq < 1
                or not isinstance(fingerprint, str) or not re.fullmatch(r'[0-9a-f]{64}', fingerprint)
                or not isinstance(text, str) or not text.strip() or len(text) > 12000):
            raise ValueError('독립 Hermes 답변 기록 형식 오류')
        identity = {'request_id': request_id, 'runtime_session_id': runtime_session_id,
                    'epoch': epoch, 'seq': seq}
        notice_id = 'independent_' + hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:32]
        with self.hold_session_storage_lock():
            session = self.read_session_record_locked(session_id)
            binding = session.get('independent_hermes_binding')
            self._validate_independent_binding(binding)
            if binding['state'] != 'attached' or binding['stored_session_id'] != stored_session_id:
                raise ValueError('저장된 독립 Hermes 세션 연결이 다릅니다.')
            requests = [item for item in session['messages'] if isinstance(item, dict) and item.get('request_id') == request_id]
            if (len(requests) != 1 or requests[0].get('role') != 'user'
                    or requests[0].get('job_id') is not None or requests[0].get('execution_owner') != 'independent'):
                raise ValueError('독립 Hermes에 제출한 기존 사용자 메시지를 확인할 수 없습니다.')
            prompt = requests[0].get('execution_prompt', requests[0].get('text'))
            if not isinstance(prompt, str):
                raise ValueError('독립 Hermes 제출 본문을 확인할 수 없습니다.')
            expected = hashlib.sha256(json.dumps({'runtime_session_id': runtime_session_id, 'text': prompt},
                                                 ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            if expected != fingerprint:
                raise ValueError('기존 사용자 메시지와 독립 Hermes 제출이 다릅니다.')
            notices = [item for item in session['messages'] if isinstance(item, dict) and item.get('request_id') == notice_id]
            if notices:
                if len(notices) != 1 or notices[0].get('independent_hermes_result') != identity or notices[0].get('text') != text or notices[0].get('result_notice') is not True:
                    raise ValueError('기록된 독립 Hermes 답변이 다릅니다.')
                # 이전 저장에서 교체 후 디렉터리 동기화가 실패했을 수 있다.
                _write_session_claim_durably(self.resolve_session_record_path(session_id), session)
                return {'state': 'recorded', 'duplicate': True, 'execution_finished': False}
            if len(session['messages']) >= HERMES_SESSION_MAX_MESSAGES:
                raise ValueError('세션 메시지 한도에 도달했습니다.')
            now = datetime.now(timezone.utc).isoformat()
            session['messages'].append({'id': uuid.uuid4().hex, 'request_id': notice_id, 'role': 'assistant',
                                        'text': text, 'created_at': now, 'job_id': None,
                                        'result_notice': True, 'independent_hermes_result': identity})
            session['updated_at'] = now
            write_record_atomically(self.resolve_session_record_path(session_id), session)
            return {'state': 'recorded', 'duplicate': False, 'execution_finished': False}

    def attach_session_job(self, session_identifier_value, request_identifier_value, job_identifier_value):
        if not isinstance(job_identifier_value, str) or not HERMES_SESSION_JOB_PATTERN.fullmatch(job_identifier_value):
            raise ValueError('작업 ID 형식 오류')
        with self.hold_session_storage_lock():
            current_session_record = self.read_session_record_locked(session_identifier_value)
            current_message_record = next((current_message_record for current_message_record in current_session_record['messages'] if current_message_record.get('request_id') == request_identifier_value), None)
            if current_message_record is None:
                raise ValueError('세션 메시지를 찾을 수 없습니다.')
            if current_message_record.get('execution_owner', 'legacy') != 'legacy':
                raise ValueError('독립 Hermes 요청에 작업별 실행을 연결할 수 없습니다.')
            if current_message_record['job_id'] not in (None, job_identifier_value):
                raise ValueError('메시지에 다른 작업이 이미 연결되어 있습니다.')
            if current_message_record['job_id'] is None:
                current_message_record['job_id'] = job_identifier_value
                current_session_record['updated_at'] = datetime.now(timezone.utc).isoformat()
                write_record_atomically(self.resolve_session_record_path(session_identifier_value), current_session_record)
            return current_message_record
