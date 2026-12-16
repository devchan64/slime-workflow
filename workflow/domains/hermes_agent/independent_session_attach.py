"""고정 Hermes의 살아 있는 세션에 한정한 신원 확인 재연결.

Hermes 내부 잠금과 전송 API에 의존한다. 고정 버전의 실험용 격리 서버에서만
설치하며, 저장 세션 재개나 서버 재시작 후 복구는 수행하지 않는다.
"""
import re


METHOD = 'slime.session.attach'


def install_live_session_attach(gateway, replay_epoch):
    if not callable(replay_epoch) or METHOD in gateway._methods:
        raise ValueError('Hermes 세션 연결 어댑터를 설치할 수 없습니다.')

    def attach(rid, params):
        if not isinstance(params, dict) or set(params) != {'session_id', 'stored_session_id', 'epoch'}:
            return gateway._err(rid, -32602, 'invalid attach parameters')
        sid, stored, epoch = params['session_id'], params['stored_session_id'], params['epoch']
        if (not isinstance(sid, str) or not re.fullmatch(r'[0-9a-f]{8}', sid)
                or not isinstance(stored, str) or not re.fullmatch(r'\d{8}_\d{6}_[0-9a-f]{6}', stored)
                or not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch)):
            return gateway._err(rid, -32602, 'invalid attach parameters')
        transport = gateway.current_transport()
        if transport is None or gateway._transport_is_dead(transport):
            return gateway._err(rid, 4007, 'session attach unavailable')
        with gateway._session_resume_lock:
            session = gateway._sessions.get(sid)
            if (epoch != replay_epoch() or not isinstance(session, dict)
                    or session.get('_finalized') or session.get('profile_home') is not None
                    or session.get('session_key') != stored
                    or gateway._session_lookup_key(session, fallback=sid) != stored
                    or gateway._reattach_refusal(rid, sid, session) is not None):
                return gateway._err(rid, 4007, 'session attach unavailable')
            with session['history_lock']:
                if (gateway._sessions.get(sid) is not session or session.get('session_key') != stored
                        or gateway._session_lookup_key(session, fallback=sid) != stored
                        or gateway._transport_is_dead(transport)):
                    return gateway._err(rid, 4007, 'session attach unavailable')
                gateway._rebind_live_transport(sid, session, transport)
                if gateway._transport_is_dead(transport):
                    return gateway._err(rid, 4007, 'session attach unavailable')
        return gateway._ok(rid, {'session_id': sid, 'stored_session_id': stored, 'epoch': epoch})

    gateway.register_method(METHOD, attach)
