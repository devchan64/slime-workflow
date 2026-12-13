import {GalleryLayout, GalleryListItem} from "./GalleryCard.jsx";
import React, {useEffect, useMemo, useState} from 'react';
import {managementCommand} from './managementCommand.js';

const DEFAULT_CLI_WORKING_DIR = 'slime-workflow';
const MESSAGE_REF_PATTERN = /^message:(\d+)$/;

/** ISO 타임스탬프를 한국 시간(Asia/Seoul) 문자열로 포맷한다. */
function formatKoreanTimestamp(rawTimestamp) {
  if (!rawTimestamp) return '';
  const parsedDate = new Date(rawTimestamp);
  if (Number.isNaN(parsedDate.getTime())) return rawTimestamp;
  return parsedDate.toLocaleString('ko-KR', {timeZone: 'Asia/Seoul', hour12: false});
}

/** 메시지의 refs에서 참조된 원본 메시지 ID 목록을 추출한다. */
function extractReferencedMessageIds(messageRecord) {
  const refList = Array.isArray(messageRecord?.refs) ? messageRecord.refs : [];
  const referencedIds = [];
  for (const refItem of refList) {
    const match = typeof refItem === 'string' ? MESSAGE_REF_PATTERN.exec(refItem.trim()) : null;
    if (match) referencedIds.push(Number(match[1]));
  }
  return referencedIds;
}

/**
 * peer_session_id와 message:ID 참조를 이용해 같은 CLI 세션의 질문·답변을 묶는다.
 * 답변에만 기록된 session_id를 원본 질문 메시지로 역전파해 스레드 단위로 조회한다.
 */
function buildSessionThreadIndex(messageList) {
  const messageSessionMap = new Map();
  for (const messageRecord of messageList) {
    const sessionId = (messageRecord.peer_session_id || '').trim();
    if (sessionId) {
      messageSessionMap.set(messageRecord.id, sessionId);
      for (const parentId of extractReferencedMessageIds(messageRecord)) {
        if (!messageSessionMap.has(parentId)) {
          messageSessionMap.set(parentId, sessionId);
        }
      }
    }
  }
  return messageSessionMap;
}

/** CLI 세션 스레드의 응답 주체(피어 CLI)와 호출 주체를 추정한다. */
function resolveSessionCallerAgent(threadMessages) {
  for (const messageRecord of threadMessages) {
    if (messageRecord.kind === 'question' && (messageRecord.from_agent === 'codex' || messageRecord.from_agent === 'antigravity')) {
      return {callerAgent: messageRecord.from_agent, peerCliAgent: messageRecord.to_agent};
    }
    if ((messageRecord.kind === 'info' || messageRecord.kind === 'review_result') && (messageRecord.to_agent === 'codex' || messageRecord.to_agent === 'antigravity')) {
      return {callerAgent: messageRecord.to_agent, peerCliAgent: messageRecord.from_agent};
    }
  }
  return {callerAgent: '', peerCliAgent: ''};
}

export default function AgentHubPanel() {
  const [agent, setAgent] = useState('codex');
  const [target, setTarget] = useState('antigravity');
  const [body, setBody] = useState('');
  const [expected, setExpected] = useState('');
  const [related, setRelated] = useState('없음');
  const [status, setStatus] = useState('미수행');
  const [source, setSource] = useState('확인 불가');
  const [session, setSession] = useState('확인 불가');
  const [reply, setReply] = useState(false);

  const [messages, setMessages] = useState([]);
  const [filterMode, setFilterMode] = useState('all');
  const [groupByCliSession, setGroupByCliSession] = useState(true);
  const [activeFollowupSession, setActiveFollowupSession] = useState('');
  const [followupMessageText, setFollowupMessageText] = useState('');
  const [followupWorkingDir, setFollowupWorkingDir] = useState(DEFAULT_CLI_WORKING_DIR);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function readBoardMessages(selectedAgent = agent) {
    const data = await managementCommand('agent-hub', 'agent-hub-read-messages', {
      agent: selectedAgent,
      only_unread: false,
      include_sent: true,
      limit: 100,
    });
    setMessages(Array.isArray(data?.messages) ? data.messages : []);
  }

  useEffect(() => {
    let cancelled = false;
    setBusy(true);
    setError('');
    readBoardMessages(agent)
      .catch(err => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [agent]);

  async function handleRefreshMessages() {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await readBoardMessages(agent);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleAcknowledgeMessage(messageId) {
    if (busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await managementCommand('agent-hub', 'agent-hub-ack-messages', {
        agent,
        message_ids: [messageId],
      });
      setNotice(`메시지 #${messageId}를 읽음 처리했습니다.`);
      await readBoardMessages(agent);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSendFollowup(event, sessionId) {
    event.preventDefault();
    if (busy || !followupMessageText.trim() || agent === 'hermes') return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const response = await managementCommand('agent-hub', 'agent-hub-chat-with-peer', {
        agent,
        message: followupMessageText.trim(),
        working_dir: followupWorkingDir.trim() || DEFAULT_CLI_WORKING_DIR,
        session_id: sessionId,
      });
      setFollowupMessageText('');
      setActiveFollowupSession('');
      setNotice(`세션 ${response.session_id}에 읽기 전용 후속 질문을 전달하고 응답(#${response.answer_message_id})을 기록했습니다.`);
      await readBoardMessages(agent);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSendBoardMessage(event) {
    event.preventDefault();
    if (!body.trim() || !expected.trim() || !related.trim() || !status.trim() || !source.trim() || !session.trim() || busy) {
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    const actor = {codex: 'Codex', antigravity: 'Antigravity', hermes: 'Hermes'}[agent];
    const message = `[Agent Hub 협업 ${reply ? '답변' : '요청'} v1]\n작업 주체: ${actor}\n출처 화면: ${source.trim()}\n출처 세션 ID: ${session.trim()}\n응답 대상·기대 결과: ${expected.trim()}\n목적·내용: ${body.trim()}\n관련 기록: ${related.trim()}\n확인 상태: ${status.trim()}`;
    try {
      await managementCommand('agent-hub', 'agent-hub-post-message', {
        agent,
        to_agent: target,
        body: message,
        kind: reply ? 'info' : 'question',
      });
      setBody('');
      setNotice('보드에 전달했습니다. 상대가 메시지함을 확인해야 합니다.');
      await readBoardMessages(agent);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const messageSessionMap = useMemo(() => buildSessionThreadIndex(messages), [messages]);

  const filteredMessages = useMemo(() => {
    return messages.filter(messageRecord => {
      if (filterMode === 'unread') {
        const isRecipient = messageRecord.to_agent === agent || messageRecord.to_agent === 'all';
        return isRecipient && !messageRecord.read_at;
      }
      if (filterMode === 'sessions') {
        return messageSessionMap.has(messageRecord.id);
      }
      return true;
    });
  }, [messages, filterMode, agent, messageSessionMap]);

  const groupedDisplayItems = useMemo(() => {
    if (!groupByCliSession) {
      return filteredMessages.map(messageRecord => ({
        type: 'single',
        key: `msg-${messageRecord.id}`,
        sessionId: messageSessionMap.get(messageRecord.id) || '',
        messages: [messageRecord],
      }));
    }
    const items = [];
    const sessionGroupMap = new Map();
    for (const messageRecord of filteredMessages) {
      const sessionId = messageSessionMap.get(messageRecord.id);
      if (sessionId) {
        if (!sessionGroupMap.has(sessionId)) {
          const groupEntry = {
            type: 'session',
            key: `session-${sessionId}`,
            sessionId,
            messages: [],
          };
          sessionGroupMap.set(sessionId, groupEntry);
          items.push(groupEntry);
        }
        sessionGroupMap.get(sessionId).messages.push(messageRecord);
      } else {
        items.push({
          type: 'single',
          key: `msg-${messageRecord.id}`,
          sessionId: '',
          messages: [messageRecord],
        });
      }
    }
    return items;
  }, [filteredMessages, groupByCliSession, messageSessionMap]);

  const MessageList = groupByCliSession ? GalleryLayout : 'ol';
  const MessageItem = groupByCliSession ? GalleryListItem : 'li';

  function renderMessageRecord(messageRecord) {
    const isUnreadForMe = (messageRecord.to_agent === agent || messageRecord.to_agent === 'all') && !messageRecord.read_at;
    const resolvedSessionId = messageSessionMap.get(messageRecord.id) || '';
    return (
      <div key={messageRecord.id}>
        <div>
          <strong>#{messageRecord.id} {messageRecord.from_agent} → {messageRecord.to_agent}</strong>
          {' '}<span>[{messageRecord.kind}]</span>
          {messageRecord.subject ? <span> · {messageRecord.subject}</span> : null}
          {' '}<span>· {formatKoreanTimestamp(messageRecord.created_at)}</span>
          {' '}<span>· {messageRecord.read_at ? '읽음' : '미확인'}</span>
          {resolvedSessionId ? <span> · 세션 {resolvedSessionId}</span> : null}
          {isUnreadForMe ? (
            <>
              {' '}
              <button
                type="button"
                disabled={busy}
                onClick={() => handleAcknowledgeMessage(messageRecord.id)}
              >
                읽음 처리
              </button>
            </>
          ) : null}
        </div>
        <pre>{messageRecord.body}</pre>
      </div>
    );
  }

  return (
    <main className="single-generator-shell">
      <article className="single-generator-page generator-page-common agent-hub-page">
        <h1>Agent Hub 협업 메시지</h1>
        <a href="/management/frame/hermes-agent/">헤르메스 대화로 돌아가기</a>
        <section aria-label="Agent Hub 협업 메시지">
          <p>
            메시지와 CLI 대화 기록은 공유 보드(runs.sqlite3)에 통합 저장됩니다. 열린 앱 채팅에 자동으로 표시되지는 않으며,
            CLI 세션은 이 화면에서 스레드별로 조회하고 읽기 전용 후속 질문을 이어갈 수 있습니다. 출처는 작성자 주장입니다.
          </p>
          <div>
            <label>
              내 에이전트{' '}
              <select
                value={agent}
                onChange={e => {
                  setAgent(e.target.value);
                  setMessages([]);
                  setNotice('');
                  setActiveFollowupSession('');
                }}
              >
                <option value="codex">Codex</option>
                <option value="antigravity">Antigravity</option>
                <option value="hermes">Hermes</option>
              </select>
            </label>{' '}
            <label>
              보기 필터{' '}
              <select value={filterMode} onChange={e => setFilterMode(e.target.value)}>
                <option value="all">전체 ({messages.length})</option>
                <option value="unread">미확인</option>
                <option value="sessions">CLI 세션</option>
              </select>
            </label>{' '}
            <label>
              <input
                type="checkbox"
                checked={groupByCliSession}
                onChange={e => setGroupByCliSession(e.target.checked)}
              />{' '}
              CLI 세션별 묶기
            </label>{' '}
            <button type="button" aria-disabled={busy} onClick={handleRefreshMessages}>
              메시지 조회
            </button>
          </div>

          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}

          {groupedDisplayItems.length === 0 ? (
            <p>표시할 메시지가 없습니다.</p>
          ) : (
            <MessageList {...(groupByCliSession ? {as:"ul",className:"gallery-result-list","aria-label":"세션별 메시지"} : {})}>
              {groupedDisplayItems.map(item => {
                if (item.type !== 'session') {
                  return <MessageItem key={item.key}>{renderMessageRecord(item.messages[0])}</MessageItem>;
                }
                const {callerAgent, peerCliAgent} = resolveSessionCallerAgent(item.messages);
                const isHermesAgent = agent === 'hermes';
                const isCallerMismatch = Boolean(callerAgent) && callerAgent !== agent;
                const followupDisabledReason = isHermesAgent
                  ? 'Hermes는 직접 CLI 피어를 호출할 수 없습니다. 내 에이전트를 Codex 또는 Antigravity로 전환하거나 아래 보드 메시지 발신을 사용하세요.'
                  : isCallerMismatch
                    ? `이 세션은 ${peerCliAgent} CLI 세션입니다. 내 에이전트를 ${callerAgent}로 선택하면 후속 질문을 이어갈 수 있습니다.`
                    : '';
                const isExpanded = activeFollowupSession === item.sessionId;
                return (
                  <MessageItem key={item.key}>
                    <div>
                      <strong>CLI 세션 스레드: {item.sessionId}</strong>
                      {' '}<span>({item.messages.length}건)</span>
                      {' '}
                      <button
                        type="button"
                        disabled={busy || Boolean(followupDisabledReason)}
                        title={followupDisabledReason || '동일 CLI 세션에 읽기 전용 후속 질문을 보냅니다.'}
                        onClick={() => setActiveFollowupSession(isExpanded ? '' : item.sessionId)}
                      >
                        {isExpanded ? '후속 질문 닫기' : '이 세션 이어가기'}
                      </button>
                    </div>
                    {followupDisabledReason && <p><small>{followupDisabledReason}</small></p>}
                    {isExpanded && !followupDisabledReason && (
                      <form onSubmit={e => handleSendFollowup(e, item.sessionId)}>
                        <label>
                          작업 디렉터리{' '}
                          <input
                            value={followupWorkingDir}
                            onChange={e => setFollowupWorkingDir(e.target.value)}
                            placeholder={DEFAULT_CLI_WORKING_DIR}
                          />
                        </label>
                        <label>
                          읽기 전용 후속 질문
                          <textarea
                            required
                            value={followupMessageText}
                            onChange={e => setFollowupMessageText(e.target.value)}
                            placeholder="파일 수정이나 셸 명령 없이 이어갈 질문을 입력하세요."
                          />
                        </label>
                        <button type="submit" disabled={busy || !followupMessageText.trim()}>
                          읽기 전용 후속 질문 보내기
                        </button>
                      </form>
                    )}
                    <details><summary>세션 메시지 · {item.messages.length}건</summary>
                      {item.messages.map(renderMessageRecord)}
                    </details>
                  </MessageItem>
                );
              })}
            </MessageList>
          )}

          <h2>보드 메시지 발신 (v1 형식)</h2>
          <form onSubmit={handleSendBoardMessage}>
            <label>
              수신자{' '}
              <select value={target} onChange={e => setTarget(e.target.value)}>
                <option value="codex">Codex</option>
                <option value="antigravity">Antigravity</option>
                <option value="hermes">Hermes</option>
                <option value="all">전체</option>
              </select>
            </label>
            <label>
              유형{' '}
              <select value={reply ? 'reply' : 'request'} onChange={e => setReply(e.target.value === 'reply')}>
                <option value="request">요청</option>
                <option value="reply">답변</option>
              </select>
            </label>
            <label>
              출처 화면
              <input required value={source} onChange={e => setSource(e.target.value)} />
            </label>
            <label>
              출처 세션 ID
              <input required value={session} onChange={e => setSession(e.target.value)} />
            </label>
            <label>
              응답 대상·기대 결과
              <input required value={expected} onChange={e => setExpected(e.target.value)} />
            </label>
            <label>
              목적·내용
              <textarea required value={body} onChange={e => setBody(e.target.value)} />
            </label>
            <label>
              관련 기록{reply ? ' (message:ID 필수)' : ''}
              <input required value={related} onChange={e => setRelated(e.target.value)} />
            </label>
            <label>
              확인 상태
              <input required value={status} onChange={e => setStatus(e.target.value)} />
            </label>
            <button disabled={busy || !body.trim() || !expected.trim()} type="submit">
              상대에게 보내기
            </button>
          </form>
        </section>
      </article>
    </main>
  );
}
