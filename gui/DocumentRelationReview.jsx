import { managementCommandIds } from './managementIds.mjs';
import { GalleryList, GalleryListItem } from './GalleryCard.jsx';
import React, { useState } from 'react';
import WriterWorkspaceHelp from './WriterWorkspaceHelp.jsx';
import { loadDocumentRelationPage } from './documentRelationPage.mjs';
import { requestErrorMessage } from './requestError.mjs';

const PENDING_APPROVAL = 'pending';
const labels = {
  queued: '추출 대기',
  failed: '추출 실패',
  no_relation: '관계 없음',
  [PENDING_APPROVAL]: '승인 대기',
  approved: '승인',
  rejected: '기각',
  recheck: '재검토 필요',
};

export default function DocumentRelationReview() {
  const [page, setPage] = useState(null),
    [offset, setOffset] = useState(0);
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  async function refreshRelationPage(nextOffset, command, id) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const result = await loadDocumentRelationPage({ offset: nextOffset, command, id });

      if (result.changeApplied && !result.page) {
        setPage(null);
        setError(
          '변경은 반영됐습니다. 검토 목록만 다시 조회하세요. ' + requestErrorMessage(result.refreshError),
        );
        return;
      }
      setPage(result.page);
      setOffset(nextOffset);
    } catch (problem) {
      setError(requestErrorMessage(problem));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section aria-label="세계관 규칙 관계 검토">
      <h2>세계관 규칙 관계 검토</h2>
      <button type="button" aria-disabled={busy} onClick={() => refreshRelationPage(0)}>
        검토 목록 조회
      </button>
      {busy && <p role="status">검토 요청을 처리하고 목록을 조회하고 있습니다.</p>}
      {error && (
        <p role="alert">
          {error}
          {page && ' 표시된 목록은 마지막 조회 결과입니다.'}
        </p>
      )}
      {error.includes('문서 폴더') && <WriterWorkspaceHelp />}
      {!error && !busy && page?.items.length === 0 && <p>검토 기록이 없습니다.</p>}
      {page?.items.length > 0 && (
        <GalleryList>
          {page.items.map((row) => (
            <GalleryListItem key={row.id}>
              <h3>
                {row.path} · {row.line}행
              </h3>
              <p>
                {labels[row.status]} · {row.model}
              </p>
              <p>
                원문 판본 <code>{row.revision}</code>
              </p>
              <blockquote>{row.source}</blockquote>
              {row.suggestion && (
                <p>
                  {row.suggestion.rule} · {row.suggestion.rule_path} · <q>{row.suggestion.citation}</q>
                </p>
              )}
              {row.history.map((event, index) => (
                <p key={index}>
                  {event.recorded_at} UTC · {labels[event.status]}
                </p>
              ))}
              {row.error && <p>{row.error}</p>}
              {row.status === PENDING_APPROVAL && (
                <>
                  <button
                    disabled={busy}
                    onClick={() =>
                      refreshRelationPage(offset, managementCommandIds.hermesRelationApprove, row.id)
                    }
                  >
                    승인
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      refreshRelationPage(offset, managementCommandIds.hermesRelationReject, row.id)
                    }
                  >
                    기각
                  </button>
                </>
              )}
              {(['queued', 'failed'].includes(row.status) || row.can_retry) && (
                <button
                  disabled={busy}
                  onClick={() =>
                    refreshRelationPage(offset, managementCommandIds.hermesRelationRetry, row.id)
                  }
                >
                  관계 추출 재시도
                </button>
              )}
            </GalleryListItem>
          ))}
        </GalleryList>
      )}
      {offset > 0 && (
        <button disabled={busy} onClick={() => refreshRelationPage(Math.max(0, offset - 20))}>
          이전
        </button>
      )}
      {page?.next_offset != null && (
        <button disabled={busy} onClick={() => refreshRelationPage(page.next_offset)}>
          다음
        </button>
      )}
    </section>
  );
}
