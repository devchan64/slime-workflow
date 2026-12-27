"""독립 Hermes 작업 접수와 재시작 대기를 직렬화한다.

호출자는 신뢰할 수 있는 SQLite 연결을 소유한다. 이 저장소는 프로세스나
원 서비스 상태를 직접 검증하지 않으며 운영 게이트웨이에는 아직 연결되지 않았다.
"""
import re
import json

from workflow.domains.hermes_agent.independent_admission_contract import (
    ADMISSION_ACTIVE_STATE,
    ADMISSION_CANCELLED_OUTCOME,
    ADMISSION_COMPLETED_OUTCOME,
    ADMISSION_DRAIN_MODE,
    ADMISSION_FAILED_OUTCOME,
    ADMISSION_OPEN_MODE,
    ADMISSION_RESULT_NOT_FOUND,
    ADMISSION_TERMINAL_STATE,
    ADMISSION_UNKNOWN_STATE,
    INTERRUPT_REQUESTED_STATE,
    INTERRUPT_SENDING_STATE,
    INTERRUPT_UNCONFIRMED_STATE,
    MESSAGE_COMPLETE_EVENT,
    MESSAGE_COMPLETE_STATUS,
    RETIREMENT_STATE_REFUSED,
)
from workflow.domains.hermes_agent.session_contract import INDEPENDENT_SUCCESS_VERIFIED


class AdmissionConflict(ValueError):
    pass


class IndependentAdmission:
    def __init__(self, connection):
        self.db = connection
        self.db.executescript(f'''
            CREATE TABLE IF NOT EXISTS independent_gate (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                mode TEXT NOT NULL CHECK(mode IN ('{ADMISSION_OPEN_MODE}','{ADMISSION_DRAIN_MODE}')),
                drain_id TEXT
            );
            INSERT OR IGNORE INTO independent_gate VALUES (1, '{ADMISSION_OPEN_MODE}', NULL);
            CREATE TABLE IF NOT EXISTS independent_admission (
                session_id TEXT NOT NULL, request_id TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('{ADMISSION_ACTIVE_STATE}','{ADMISSION_UNKNOWN_STATE}','{ADMISSION_TERMINAL_STATE}')),
                terminal_outcome TEXT, fingerprint TEXT, runtime_session_id TEXT, user_row_id INTEGER,
                result_epoch TEXT, result_seq INTEGER, server_epoch TEXT,
                PRIMARY KEY(session_id, request_id)
            );
            CREATE TABLE IF NOT EXISTS independent_interrupt (
                session_id TEXT NOT NULL, request_id TEXT NOT NULL, runtime_session_id TEXT NOT NULL,
                server_epoch TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('{INTERRUPT_SENDING_STATE}','{INTERRUPT_REQUESTED_STATE}','{INTERRUPT_UNCONFIRMED_STATE}')),
                PRIMARY KEY(session_id, request_id)
            );
        ''')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            columns = {row[1] for row in self.db.execute('PRAGMA table_info(independent_admission)')}
            if 'fingerprint' not in columns:
                self.db.execute('ALTER TABLE independent_admission ADD COLUMN fingerprint TEXT')
            if 'runtime_session_id' not in columns:
                self.db.execute('ALTER TABLE independent_admission ADD COLUMN runtime_session_id TEXT')
            if 'user_row_id' not in columns:
                self.db.execute('ALTER TABLE independent_admission ADD COLUMN user_row_id INTEGER')
            if 'result_epoch' not in columns:
                self.db.execute('ALTER TABLE independent_admission ADD COLUMN result_epoch TEXT')
            if 'result_seq' not in columns:
                self.db.execute('ALTER TABLE independent_admission ADD COLUMN result_seq INTEGER')
            if 'server_epoch' not in columns:
                self.db.execute('ALTER TABLE independent_admission ADD COLUMN server_epoch TEXT')

    @staticmethod
    def _request(session_id, request_id):
        if not isinstance(session_id, str) or not re.fullmatch(r'[0-9a-f]{32}', session_id):
            raise ValueError('SLIME 세션 ID 형식 오류')
        if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', request_id):
            raise ValueError('요청 ID 형식 오류')

    @staticmethod
    def _drain_id(drain_id):
        if not isinstance(drain_id, str) or not re.fullmatch(r'[0-9a-f]{32}', drain_id):
            raise ValueError('재시작 대기 ID 형식 오류')

    def admit(self, session_id, request_id, fingerprint):
        self._request(session_id, request_id)
        if not isinstance(fingerprint, str) or not re.fullmatch(r'[0-9a-f]{64}', fingerprint):
            raise ValueError('요청 지문 형식 오류')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            existing = self.db.execute('SELECT state, terminal_outcome, fingerprint FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if existing:
                if existing[2] != fingerprint:
                    raise AdmissionConflict('같은 요청 ID의 입력이 다르거나 확인되지 않습니다.')
                return {'state': existing[0], 'outcome': existing[1], 'duplicate': True}
            mode = self.db.execute('SELECT mode FROM independent_gate WHERE singleton=1').fetchone()[0]
            if mode != ADMISSION_OPEN_MODE:
                raise AdmissionConflict('Hermes 재시작 대기 중에는 신규 요청을 접수할 수 없습니다.')
            active = self.db.execute(
                "SELECT 1 FROM independent_admission WHERE session_id=? AND state != ? LIMIT 1",
                (session_id, ADMISSION_TERMINAL_STATE),
            ).fetchone()
            if active:
                raise AdmissionConflict('이 대화에 확인되지 않은 이전 요청이 있습니다.')
            self.db.execute(
                'INSERT INTO independent_admission (session_id, request_id, state, terminal_outcome, '
                'fingerprint) VALUES (?, ?, ?, NULL, ?)',
                (session_id, request_id, ADMISSION_ACTIVE_STATE, fingerprint),
            )
            return {'state': ADMISSION_ACTIVE_STATE, 'duplicate': False}

    def record_submit_receipt(self, session_id, request_id, runtime_session_id, user_row_id, server_epoch):
        """서버가 반환한 사용자 행 ID를 접수와 연결한다. 종료 증거는 아니다."""
        self._request(session_id, request_id)
        if (not isinstance(runtime_session_id, str) or not re.fullmatch(r'[0-9a-f]{8}', runtime_session_id)
                or type(user_row_id) is not int or user_row_id < 1
                or not isinstance(server_epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', server_epoch)):
            raise ValueError('Hermes 제출 확인 형식 오류')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT state, runtime_session_id, user_row_id, server_epoch FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if row is None or row[0] == ADMISSION_TERMINAL_STATE:
                raise AdmissionConflict('진행 중인 접수를 찾을 수 없습니다.')
            if row[1:] not in ((None, None, None), (runtime_session_id, user_row_id, server_epoch)):
                raise AdmissionConflict('Hermes 제출 확인이 기존 기록과 다릅니다.')
            self.db.execute('UPDATE independent_admission SET runtime_session_id=?, user_row_id=?, server_epoch=? WHERE session_id=? AND request_id=?', (runtime_session_id, user_row_id, server_epoch, session_id, request_id))

    def verify_success_from_journal(self, session_id, request_id, epoch, seq):
        """성공 결과만 확인한다. 실행기 정리가 끝났다는 뜻이 아니다."""
        self._request(session_id, request_id)
        if not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch) or type(seq) is not int or seq < 1:
            raise ValueError('Hermes 이벤트 식별자 형식 오류')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT state, terminal_outcome, runtime_session_id, user_row_id, result_epoch, result_seq, server_epoch FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if row is None or row[2] is None or row[3] is None or row[6] != epoch:
                raise AdmissionConflict('제출 행의 확인 기록이 없습니다.')
            if row[0] == ADMISSION_TERMINAL_STATE and row[1] != ADMISSION_COMPLETED_OUTCOME:
                raise AdmissionConflict('기존 종료 결과와 다릅니다.')
            if row[4:6] not in ((None, None), (epoch, seq)):
                raise AdmissionConflict('이미 확인한 결과 이벤트와 다릅니다.')
            event = self.db.execute('SELECT payload FROM hermes_event_record WHERE session_id=? AND epoch=? AND seq=?', (row[2], epoch, seq)).fetchone()
            if event is None:
                raise AdmissionConflict('저장된 종료 이벤트가 없습니다.')
            try:
                event = json.loads(event[0])
            except (ValueError, TypeError) as error:
                raise AdmissionConflict('저장된 종료 이벤트가 손상되었습니다.') from error
            payload = event.get('payload') if isinstance(event, dict) else None
            receipt = payload.get('persisted_turn') if isinstance(payload, dict) else None
            if (not isinstance(event, dict) or event.get('type') != MESSAGE_COMPLETE_EVENT or event.get('session_id') != row[2]
                    or not isinstance(payload, dict) or payload.get('status') != MESSAGE_COMPLETE_STATUS
                    or not isinstance(receipt, dict) or receipt.get('complete') is not True
                    or type(receipt.get('user_row_id')) is not int or receipt['user_row_id'] != row[3]
                    or type(receipt.get('final_assistant_row_id')) is not int or receipt['final_assistant_row_id'] < 1
                    or not isinstance(receipt.get('row_ids'), list)
                    or any(type(item) is not int or item < 1 for item in receipt['row_ids'])
                    or row[3] not in receipt['row_ids'] or receipt['final_assistant_row_id'] not in receipt['row_ids']):
                raise AdmissionConflict('완전한 성공과 제출 행의 일치가 확인되지 않았습니다.')
            self.db.execute('UPDATE independent_admission SET result_epoch=?, result_seq=? WHERE session_id=? AND request_id=?', (epoch, seq, session_id, request_id))
            return {'state': row[0], 'result': INDEPENDENT_SUCCESS_VERIFIED, 'restart_safe': False}

    def reconcile_recorded_success(self, session_id, request_id):
        """제출 확인 전에 저장된 성공 이벤트를 찾는다. 종료 판정은 하지 않는다."""
        self._request(session_id, request_id)
        row = self.db.execute('SELECT runtime_session_id, user_row_id, result_epoch, result_seq, server_epoch FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
        if row is None or row[0] is None or row[1] is None or row[4] is None:
            raise AdmissionConflict('제출 행의 확인 기록이 없습니다.')
        if row[2] is not None or row[3] is not None:
            if row[2] is None or row[3] is None:
                raise AdmissionConflict('저장된 결과 연결이 불완전합니다.')
            return self.verify_success_from_journal(session_id, request_id, row[2], row[3])
        exists = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hermes_event_record'").fetchone()
        if not exists:
            return {'result': ADMISSION_RESULT_NOT_FOUND, 'restart_safe': False}
        # 검색 상한을 넘으면 이전 완료가 숨겨졌을 수 있으므로 추정하지 않는다.
        candidates = self.db.execute(
            "SELECT epoch, seq, payload FROM hermes_event_record WHERE session_id=? AND epoch=? AND "
            "json_extract(payload, '$.type')=? ORDER BY rowid DESC LIMIT 513",
            (row[0], row[4], MESSAGE_COMPLETE_EVENT),
        ).fetchall()
        if len(candidates) > 512:
            raise AdmissionConflict('이벤트 검색 범위를 초과했습니다. 원본 이력 확인이 필요합니다.')
        matches = []
        for epoch, seq, raw in candidates:
            try:
                event = json.loads(raw)
            except (TypeError, ValueError) as error:
                raise AdmissionConflict('저장된 이벤트가 손상되었습니다.') from error
            payload = event.get('payload') if isinstance(event, dict) else None
            turn = payload.get('persisted_turn') if isinstance(payload, dict) else None
            if (isinstance(event, dict) and event.get('type') == MESSAGE_COMPLETE_EVENT
                    and isinstance(turn, dict) and type(turn.get('user_row_id')) is int
                    and turn['user_row_id'] == row[1] and turn.get('complete') is True):
                matches.append((epoch, seq))
        if len(matches) > 1:
            raise AdmissionConflict('동일 제출 행에 대한 완료 이벤트가 여러 건입니다.')
        if not matches:
            return {'result': ADMISSION_RESULT_NOT_FOUND, 'restart_safe': False}
        return self.verify_success_from_journal(session_id, request_id, *matches[0])

    def _count_unresolved_requests(self) -> int:
        """호출자의 트랜잭션 안에서 결과가 불명확한 접수까지 포함해 센다."""
        return self.db.execute(
            'SELECT count(*) FROM independent_admission WHERE state != ?',
            (ADMISSION_TERMINAL_STATE,),
        ).fetchone()[0]

    def begin_drain(self, drain_id):
        self._drain_id(drain_id)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            mode, current = self.db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
            if mode == ADMISSION_DRAIN_MODE and current != drain_id:
                raise AdmissionConflict('다른 재시작 대기가 진행 중입니다.')
            self.db.execute(
                "UPDATE independent_gate SET mode=?, drain_id=? WHERE singleton=1",
                (ADMISSION_DRAIN_MODE, drain_id,),
            )
            count = self._count_unresolved_requests()
            return {'state': ADMISSION_DRAIN_MODE, 'unresolved': count, 'idle': count == 0}

    def list_unresolved(self, drain_id, *, limit=100):
        """동일 대기 ID의 미종료 접수만 조회한다. 요청 본문은 저장·반환하지 않는다."""
        self._drain_id(drain_id)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError('조회 한도 형식 오류')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
            if row != (ADMISSION_DRAIN_MODE, drain_id):
                raise AdmissionConflict('대상 재시작 대기가 일치하지 않습니다.')
            count = self._count_unresolved_requests()
            rows = self.db.execute("""SELECT a.session_id, a.request_id, a.state, a.result_epoch, a.result_seq, i.state
                FROM independent_admission a LEFT JOIN independent_interrupt i
                ON i.session_id=a.session_id AND i.request_id=a.request_id
                WHERE a.state != ? ORDER BY a.session_id, a.request_id LIMIT ?""", (ADMISSION_TERMINAL_STATE, limit,)).fetchall()
            return {'total': count, 'items': [
                {'session_id': session, 'request_id': request, 'state': state,
                 'result_verified': epoch is not None and seq is not None, 'interrupt_state': interrupt}
                for session, request, state, epoch, seq, interrupt in rows], 'truncated': count > len(rows)}

    def mark_unknown(self, session_id, request_id):
        self._request(session_id, request_id)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT state FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if row is None or row[0] == ADMISSION_TERMINAL_STATE:
                raise AdmissionConflict('진행 중인 접수를 찾을 수 없습니다.')
            self.db.execute(
                "UPDATE independent_admission SET state=? WHERE session_id=? AND request_id=?",
                (ADMISSION_UNKNOWN_STATE, session_id, request_id),
            )

    def begin_interrupt(self, session_id, request_id, runtime_session_id, epoch):
        """제출 확인된 대상에 중단 의도를 한 번 기록한다."""
        self._request(session_id, request_id)
        if (not isinstance(runtime_session_id, str) or not re.fullmatch(r'[0-9a-f]{8}', runtime_session_id)
                or not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch)):
            raise ValueError('중단 대상 형식 오류')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            existing = self.db.execute('SELECT runtime_session_id, server_epoch, state FROM independent_interrupt WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if existing:
                if existing[:2] != (runtime_session_id, epoch):
                    raise AdmissionConflict('기존 중단 대상이 다릅니다.')
                return {'state': existing[2], 'duplicate': True}
            row = self.db.execute('SELECT state, runtime_session_id, server_epoch, user_row_id FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if (
                row is None
                or row[0] != ADMISSION_ACTIVE_STATE
                or row[1:3] != (runtime_session_id, epoch)
                or type(row[3]) is not int
                or row[3] < 1
            ):
                raise AdmissionConflict('제출이 확인된 진행 중 작업이 아닙니다.')
            self.db.execute(
                "INSERT INTO independent_interrupt VALUES (?, ?, ?, ?, ?)",
                (session_id, request_id, runtime_session_id, epoch, INTERRUPT_SENDING_STATE),
            )
            return {'state': INTERRUPT_SENDING_STATE, 'duplicate': False}

    def finish_interrupt(self, session_id, request_id, confirmed):
        self._request(session_id, request_id)
        if type(confirmed) is not bool:
            raise ValueError('중단 응답 형식 오류')
        state = INTERRUPT_REQUESTED_STATE if confirmed else INTERRUPT_UNCONFIRMED_STATE
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT state FROM independent_interrupt WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if row != (INTERRUPT_SENDING_STATE,):
                raise AdmissionConflict('전송 중인 중단 요청이 없습니다.')
            self.db.execute('UPDATE independent_interrupt SET state=? WHERE session_id=? AND request_id=?', (state, session_id, request_id))
        return {'state': state, 'duplicate': False}

    def record_terminal(self, session_id, request_id, outcome):
        """호출자가 원 서비스의 종료를 확인한 뒤에만 호출한다."""
        self._request(session_id, request_id)
        if outcome not in (ADMISSION_COMPLETED_OUTCOME, ADMISSION_FAILED_OUTCOME, ADMISSION_CANCELLED_OUTCOME):
            raise ValueError('종료 결과 형식 오류')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT state, terminal_outcome FROM independent_admission WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if row is None or (row[0] == ADMISSION_TERMINAL_STATE and row[1] != outcome):
                raise AdmissionConflict('접수 또는 종료 결과가 일치하지 않습니다.')
            interrupt = self.db.execute('SELECT state FROM independent_interrupt WHERE session_id=? AND request_id=?', (session_id, request_id)).fetchone()
            if interrupt and interrupt[0] in (INTERRUPT_SENDING_STATE, INTERRUPT_UNCONFIRMED_STATE):
                raise AdmissionConflict('중단 요청의 결과가 확인되지 않았습니다.')
            self.db.execute(
                "UPDATE independent_admission SET state=?, terminal_outcome=? WHERE session_id=? AND "
                "request_id=?",
                (ADMISSION_TERMINAL_STATE, outcome, session_id, request_id),
            )

    def reopen(self, drain_id):
        """호출자가 서버 준비를 확인한 뒤 같은 대기 ID로 접수를 다시 연다."""
        self._drain_id(drain_id)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            mode, current = self.db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
            unresolved = self._count_unresolved_requests()
            if mode != ADMISSION_DRAIN_MODE or current != drain_id or unresolved:
                raise AdmissionConflict('재시작 대기 또는 미완료 작업을 확인하세요.')
            retirement_table = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_retirement'").fetchone()
            if retirement_table:
                retirement = self.db.execute('SELECT state FROM independent_retirement WHERE drain_id=?', (drain_id,)).fetchone()
                if retirement and retirement[0] != RETIREMENT_STATE_REFUSED:
                    raise AdmissionConflict('서버 종료 준비 또는 정리 상태가 확인되지 않았습니다.')
            self.db.execute(
                "UPDATE independent_gate SET mode=?, drain_id=NULL WHERE singleton=1",
                (ADMISSION_OPEN_MODE,),
            )

    def cancel_drain(self, drain_id):
        """종료 준비가 시작되지 않았거나 서버가 거절한 대기만 취소한다.

        서버가 여전히 접수 가능한 동일 대상인지는 호출자가 확인해야 한다.
        미완료 접수는 유지하며 세션별 중복 접수 제한도 그대로 적용된다.
        """
        self._drain_id(drain_id)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            gate = self.db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
            if gate != (ADMISSION_DRAIN_MODE, drain_id):
                raise AdmissionConflict('취소할 재시작 대기가 일치하지 않습니다.')
            table = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_retirement'").fetchone()
            if table:
                retirement = self.db.execute('SELECT state FROM independent_retirement WHERE drain_id=?', (drain_id,)).fetchone()
                if retirement is not None and retirement[0] != RETIREMENT_STATE_REFUSED:
                    raise AdmissionConflict('서버 종료 준비가 시작되었거나 결과가 확인되지 않았습니다.')
            unresolved = self._count_unresolved_requests()
            self.db.execute(
                "UPDATE independent_gate SET mode=?, drain_id=NULL WHERE singleton=1",
                (ADMISSION_OPEN_MODE,),
            )
            return {'state': ADMISSION_OPEN_MODE, 'unresolved': unresolved}
