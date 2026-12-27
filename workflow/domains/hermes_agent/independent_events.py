"""독립 Hermes의 세션 이벤트를 순서와 재생 세대를 유지해 기록한다.

호출자가 신뢰할 수 있는 디렉터리의 SQLite 연결을 제공한다. 이 기록은
기존 작업 완료 판정이나 서버 재접속을 대신하지 않는다.
"""
import json
import re
import sqlite3
import threading
from contextlib import closing

from workflow.domains.hermes_agent.independent_admission_contract import (
    ADMISSION_TERMINAL_STATE,
    GATEWAY_READY_EVENT,
    MESSAGE_COMPLETE_EVENT,
    MESSAGE_COMPLETE_STATUS,
    RPC_EVENT_METHOD,
)


class EventContinuityError(ValueError):
    """재생 누락 또는 서버 세대 불일치로 자동 진행할 수 없다."""


class IndependentEventJournal:
    def __init__(self, connection):
        self.db = connection
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS hermes_event_cursor (
                session_id TEXT PRIMARY KEY, epoch TEXT NOT NULL, last_seq INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS hermes_event_record (
                session_id TEXT NOT NULL, epoch TEXT NOT NULL, seq INTEGER NOT NULL,
                payload TEXT NOT NULL, PRIMARY KEY(session_id, epoch, seq)
            );
            CREATE TABLE IF NOT EXISTS hermes_event_consumer (
                consumer TEXT NOT NULL, session_id TEXT NOT NULL, epoch TEXT NOT NULL,
                last_seq INTEGER NOT NULL, PRIMARY KEY(consumer, session_id)
            );
        ''')

    @staticmethod
    def _identity(session_id, epoch):
        if not isinstance(session_id, str) or not re.fullmatch(r'[0-9a-f]{8}', session_id):
            raise ValueError('Hermes 실행 세션 ID 형식 오류')
        if not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch):
            raise ValueError('Hermes 이벤트 세대 형식 오류')

    def append(self, session_id, epoch, events, *, truncated=False, expected_latest=None):
        """실시간·재생 이벤트를 하나의 트랜잭션에 기록한다.

        events는 서버가 session.events.since에서 반환하는 params 객체 목록이다.
        첫 이벤트는 1부터 이어져야 하며 빈 결과도 기존 세대와 대조한다.
        """
        self._identity(session_id, epoch)
        if type(truncated) is not bool or not isinstance(events, list) or len(events) > 512:
            raise ValueError('Hermes 이벤트 입력 형식 오류')
        if expected_latest is not None and (type(expected_latest) is not int or expected_latest < 0):
            raise ValueError('Hermes 최신 이벤트 순번 오류')
        if truncated:
            raise EventContinuityError('서버 이벤트 재생이 잘렸습니다.')
        encoded = []
        for event in events:
            if (not isinstance(event, dict) or event.get('session_id') != session_id
                    or type(event.get('seq')) is not int or event['seq'] < 1
                    or not isinstance(event.get('type'), str) or not event['type']):
                raise ValueError('Hermes 이벤트 형식 오류')
            raw = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
            if len(raw.encode()) > 4 * 1024 * 1024:
                raise ValueError('Hermes 이벤트 크기 초과')
            encoded.append((event['seq'], raw))
        with self.db:
            # IMMEDIATE는 커서와 이벤트의 읽기·쓰기를 다른 연결과 직렬화한다.
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT epoch, last_seq FROM hermes_event_cursor WHERE session_id=?', (session_id,)).fetchone()
            if row is not None and row[0] != epoch:
                raise EventContinuityError('Hermes 서버 이벤트 세대가 변경되었습니다.')
            last_seq = row[1] if row else 0
            accepted = 0
            for seq, raw in encoded:
                if seq <= last_seq:
                    previous = self.db.execute('SELECT payload FROM hermes_event_record WHERE session_id=? AND epoch=? AND seq=?', (session_id, epoch, seq)).fetchone()
                    if previous is None or previous[0] != raw:
                        raise EventContinuityError('중복 이벤트의 내용이 다르거나 기록이 없습니다.')
                    continue
                if seq != last_seq + 1:
                    raise EventContinuityError('Hermes 이벤트 순번이 누락되었습니다.')
                self.db.execute('INSERT INTO hermes_event_record VALUES (?, ?, ?, ?)', (session_id, epoch, seq, raw))
                last_seq = seq
                accepted += 1
            if expected_latest is not None and last_seq != expected_latest:
                raise EventContinuityError('Hermes 최신 순번과 기록된 이벤트가 다릅니다.')
            self.db.execute('INSERT INTO hermes_event_cursor VALUES (?, ?, ?) ON CONFLICT(session_id) DO UPDATE SET last_seq=excluded.last_seq', (session_id, epoch, last_seq))
        return {'last_seq': last_seq, 'accepted': accepted}

    def apply_replay(self, session_id, expected_epoch, replay):
        """서버 재생 응답을 검증해 원자적으로 기록한다. 전송·재접속은 하지 않는다."""
        self._identity(session_id, expected_epoch)
        if not isinstance(replay, dict) or replay.get('epoch') != expected_epoch:
            raise EventContinuityError('Hermes 재생 세대가 다릅니다.')
        events, count = replay.get('events'), replay.get('count')
        if not isinstance(events, list) or type(count) is not int or count != len(events):
            raise ValueError('Hermes 재생 이벤트 수가 다릅니다.')
        if not isinstance(replay.get('open_requests'), list):
            raise ValueError('Hermes 미응답 요청 형식 오류')
        if replay['open_requests']:
            raise EventContinuityError('처리되지 않은 서버 요청이 있습니다.')
        if type(replay.get('truncated')) is not bool or type(replay.get('latest_seq')) is not int:
            raise ValueError('Hermes 재생 상태 형식 오류')
        return self.append(session_id, expected_epoch, events, truncated=replay['truncated'],
                           expected_latest=replay['latest_seq'])

    def deliver(self, consumer, session_id, epoch, callback, *, limit=100):
        """기록된 이벤트를 순서대로 전달하고 성공한 이벤트까지만 확인한다.

        callback은 중복 호출에 안전해야 한다. 호출 직후나 확인 기록 전에 장애가
        나거나 동일 소비자가 동시에 실행되면 같은 이벤트가 다시 전달된다.
        """
        self._identity(session_id, epoch)
        if not isinstance(consumer, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', consumer):
            raise ValueError('이벤트 소비자 ID 형식 오류')
        if not callable(callback) or type(limit) is not int or not 1 <= limit <= 512:
            raise ValueError('이벤트 소비자 또는 제한 오류')
        cursor = self.db.execute('SELECT epoch, last_seq FROM hermes_event_cursor WHERE session_id=?',
                                 (session_id,)).fetchone()
        if cursor is None or cursor[0] != epoch:
            raise EventContinuityError('기록된 세션 이벤트 세대를 확인할 수 없습니다.')
        row = self.db.execute('SELECT epoch, last_seq FROM hermes_event_consumer WHERE consumer=? AND session_id=?',
                              (consumer, session_id)).fetchone()
        if row and (row[0] != epoch or row[1] > cursor[1]):
            raise EventContinuityError('이벤트 소비자 기록이 세션 기록과 다릅니다.')
        last_seq = row[1] if row else 0
        rows = self.db.execute('SELECT seq, payload FROM hermes_event_record WHERE session_id=? AND epoch=? AND seq>? ORDER BY seq LIMIT ?',
                               (session_id, epoch, last_seq, limit)).fetchall()
        delivered = 0
        for seq, payload in rows:
            if seq != last_seq + 1:
                raise EventContinuityError('전달할 이벤트 순번이 누락되었습니다.')
            event = json.loads(payload)
            callback({'jsonrpc': '2.0', 'method': RPC_EVENT_METHOD, 'params': event})
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                current = self.db.execute('SELECT epoch, last_seq FROM hermes_event_consumer WHERE consumer=? AND session_id=?',
                                          (consumer, session_id)).fetchone()
                if current is None and last_seq == 0:
                    self.db.execute('INSERT INTO hermes_event_consumer VALUES (?, ?, ?, ?)',
                                    (consumer, session_id, epoch, seq))
                elif current == (epoch, last_seq):
                    self.db.execute('UPDATE hermes_event_consumer SET last_seq=? WHERE consumer=? AND session_id=?',
                                    (seq, consumer, session_id))
                else:
                    raise EventContinuityError('동일 소비자의 전달 기록이 동시에 변경되었습니다.')
            last_seq = seq
            delivered += 1
        if not rows and last_seq < cursor[1]:
            raise EventContinuityError('전달할 이벤트 기록이 없습니다.')
        return {'last_seq': last_seq, 'delivered': delivered, 'remaining': last_seq < cursor[1]}


class IndependentEventReceiver:
    """RPC 수신 스레드에서 세대를 확인하고 세션 이벤트를 기록한다.

    connection_factory는 호출 스레드에서 사용할 새 SQLite 연결을 반환해야 한다.
    on_event는 저장이 완료된 이후 실행되며 실패하면 RPC 수신을 중단해야 한다.
    history_store가 지정되면 제출 행과 일치한 완료 답변을 기존 세션에
    반영한 뒤 이벤트를 전달한다. 세션 없는 이벤트는 그대로 전달한다.
    """
    def __init__(self, connection_factory, on_event, *, history_store=None):
        if not callable(connection_factory) or not callable(on_event):
            raise ValueError('이벤트 저장소 또는 수신자가 잘못되었습니다.')
        if history_store is not None:
            from workflow.domains.hermes_agent.session_store import HermesSessionStore
            if not isinstance(history_store, HermesSessionStore):
                raise ValueError('Hermes 대화 저장소가 잘못되었습니다.')
        self._connection_factory = connection_factory
        self._on_event = on_event
        self._history_store = history_store
        self._epoch = None
        self._buffer_lock = threading.Lock()
        self._buffers = {}
        self._buffer_error = False

    def hold_session(self, session_id):
        """재연결·구독 전에 호출한다. 이미 수신한 이벤트는 되돌릴 수 없다."""
        if not isinstance(session_id, str) or not re.fullmatch(r'[0-9a-f]{8}', session_id):
            raise ValueError('Hermes 실행 세션 ID 형식 오류')
        with self._buffer_lock:
            if self._buffer_error or session_id in self._buffers:
                raise EventContinuityError('이벤트 보관 상태를 확인할 수 없습니다.')
            self._buffers[session_id] = [[], 0, False]

    def release_session(self, session_id, *, validate=None):
        """재생을 기록한 뒤 보관 이벤트를 순서대로 처리한다.

        실패 시 수신기를 다시 사용하지 말고 RPC 연결을 닫아야 한다.
        처리 중 수신된 이벤트도 같은 버퍼에서 순서대로 비운다.
        """
        if validate is not None and not callable(validate):
            raise ValueError('이벤트 소유권 검사 함수가 잘못되었습니다.')
        with self._buffer_lock:
            if (self._buffer_error or session_id not in self._buffers
                    or self._buffers[session_id][2]):
                raise EventContinuityError('이벤트 보관 상태를 확인할 수 없습니다.')
            self._buffers[session_id][2] = True
        while True:
            with self._buffer_lock:
                if self._buffer_error or session_id not in self._buffers:
                    raise EventContinuityError('이벤트 보관 상태를 확인할 수 없습니다.')
                frames = self._buffers[session_id][0]
                if not frames:
                    del self._buffers[session_id]
                    return
                self._buffers[session_id] = [[], 0, True]
            try:
                for frame in frames:
                    if validate is not None and not validate():
                        raise EventContinuityError('이벤트 보관 해제 중 세션 소유권을 잃었습니다.')
                    self._process_frame(frame)
            except Exception:
                with self._buffer_lock:
                    self._buffer_error = True
                raise

    def holds_session(self, session_id):
        with self._buffer_lock:
            return (not self._buffer_error and session_id in self._buffers
                    and not self._buffers[session_id][2])

    def __call__(self, frame):
        if (not isinstance(frame, dict) or frame.get('jsonrpc') != '2.0'
                or frame.get('method') != RPC_EVENT_METHOD or not isinstance(frame.get('params'), dict)):
            raise ValueError('Hermes 이벤트 프레임 형식 오류')
        session_id = frame['params'].get('session_id')
        with self._buffer_lock:
            if self._buffer_error:
                raise EventContinuityError('이벤트 보관 상태를 확인할 수 없습니다.')
            if session_id in self._buffers:
                raw = json.dumps(frame, ensure_ascii=False, allow_nan=False)
                size = len(raw.encode('utf-8'))
                frames, total, _releasing = self._buffers[session_id]
                if len(frames) >= 512 or total + size > 4 * 1024 * 1024:
                    self._buffer_error = True
                    raise EventContinuityError('재생 중 이벤트 보관 한도를 초과했습니다.')
                frames.append(json.loads(raw))
                self._buffers[session_id][1] += size
                return
        self._process_frame(frame)

    def _process_frame(self, frame):
        event = frame['params']
        if event.get('type') == GATEWAY_READY_EVENT:
            payload = event.get('payload')
            epoch = payload.get('replay_epoch') if isinstance(payload, dict) else None
            if not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch):
                raise ValueError('Hermes 이벤트 세대 형식 오류')
            if self._epoch is not None and self._epoch != epoch:
                raise EventContinuityError('연결 중 Hermes 이벤트 세대가 변경되었습니다.')
            self._epoch = epoch
        elif event.get('session_id'):
            if self._epoch is None:
                raise EventContinuityError('서버 이벤트 세대가 확인되지 않았습니다.')
            with closing(self._connection_factory()) as connection:
                journal = IndependentEventJournal(connection)
                journal.append(event['session_id'], self._epoch, [event])
                payload = event.get('payload')
                receipt = payload.get('persisted_turn') if isinstance(payload, dict) else None
                if (event.get('type') == MESSAGE_COMPLETE_EVENT and isinstance(payload, dict)
                        and payload.get('status') == MESSAGE_COMPLETE_STATUS and isinstance(receipt, dict)
                        and receipt.get('complete') is True and type(receipt.get('user_row_id')) is int):
                    table = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_admission'").fetchone()
                    if table:
                        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
                        admission = IndependentAdmission(connection)
                        matches = connection.execute(
                            "SELECT session_id, request_id FROM independent_admission WHERE runtime_session_id=? AND "
                            "server_epoch=? AND user_row_id=? AND state != ? LIMIT 2",
                            (event['session_id'], self._epoch, receipt['user_row_id'], ADMISSION_TERMINAL_STATE),
                        ).fetchall()
                        if len(matches) > 1:
                            raise EventContinuityError('이벤트와 연결된 접수가 유일하지 않습니다.')
                        if matches:
                            admission.verify_success_from_journal(*matches[0], self._epoch, event['seq'])
                            if self._history_store is not None:
                                from workflow.domains.hermes_agent.independent_history import record_verified_answer
                                record_verified_answer(self._history_store, admission, journal, *matches[0])
        self._on_event(frame)


def replay_owned_session(journal, rpc, session_id, stored_session_id, runtime_session_id):
    """현재 연결의 소유 세션만 재생한다. 결과 전달과 재접속은 호출자가 담당한다."""
    epoch = rpc.current_epoch()
    journal._identity(runtime_session_id, epoch)
    if not rpc.owns_runtime_session(session_id, stored_session_id, runtime_session_id):
        raise EventContinuityError('현재 연결에서 세션 소유권을 확인할 수 없습니다.')
    row = journal.db.execute('SELECT epoch, last_seq FROM hermes_event_cursor WHERE session_id=?',
                             (runtime_session_id,)).fetchone()
    if row and row[0] != epoch:
        raise EventContinuityError('Hermes 서버 이벤트 세대가 변경되었습니다.')
    last_seen = row[1] if row else 0
    replay = rpc.call('session.events.since', {'session_id': runtime_session_id, 'last_seen': last_seen})
    # 재생 RPC 대기 중 연결이 교체되거나 종료되면 이 응답을 적용하지 않는다.
    if rpc.current_epoch() != epoch or not rpc.owns_runtime_session(session_id, stored_session_id, runtime_session_id):
        raise EventContinuityError('재생 중 세션 소유권을 잃었습니다.')
    return journal.apply_replay(runtime_session_id, epoch, replay)


def replay_buffered_owned_session(journal, rpc, receiver, session_id, stored_session_id, runtime_session_id):
    """구독 전에 보관을 시작한 세션을 재생하고 실시간 수신을 재개한다.

    재생만으로 저장된 이벤트는 journal.deliver로 별도 전달해야 한다.
    실패하면 연결을 닫는다. 세션 소유권 복구 자체는 수행하지 않는다.
    """
    if not isinstance(receiver, IndependentEventReceiver):
        raise ValueError('Hermes 이벤트 수신기가 필요합니다.')
    try:
        if getattr(rpc, '_on_event', None) is not receiver or not receiver.holds_session(runtime_session_id):
            raise EventContinuityError('연결의 이벤트 보관을 확인할 수 없습니다.')
        epoch = rpc.current_epoch()
        result = replay_owned_session(journal, rpc, session_id, stored_session_id, runtime_session_id)
        receiver.release_session(runtime_session_id, validate=lambda: (
            rpc.current_epoch() == epoch
            and rpc.owns_runtime_session(session_id, stored_session_id, runtime_session_id)))
        if (rpc.current_epoch() != epoch
                or not rpc.owns_runtime_session(session_id, stored_session_id, runtime_session_id)):
            raise EventContinuityError('재생 후 세션 소유권을 잃었습니다.')
        return result
    except Exception:
        rpc.close()
        raise
