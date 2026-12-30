import React from 'react';
import UiIcon from './UiIcon.jsx';

const HISTORY_VIEW = 'history';

// 이력 화면은 formHref로 돌아가고, 입력 화면은 작성 중인 초안을 유지하도록 새 탭을 연다.
export function GeneratorPageNavigation({
  formHref, historyHref, navigate, locked, jobHref, reviewHref,
}) {
  return (
    <nav className="generator-page-navigation" aria-label="생성기 페이지 이동">
      <div className="ui-segmented-track">
        {formHref ? <a href={formHref}>입력폼</a> : <span aria-current="page">입력폼</span>}
        {formHref ? (
          <span aria-current="page">생성 이력</span>
        ) : (
          <a href={historyHref} target="_blank" rel="noopener">
            생성 이력 <UiIcon name="open" /><small>새 탭</small>
          </a>
        )}
      </div>
      {navigate && (
        <button type="button" disabled={locked} onClick={() => navigate(HISTORY_VIEW)}>
          현재 탭에서 이력 보기
        </button>
      )}
      {jobHref && (
        <a className="ui-button-link" href={jobHref} target="_blank" rel="noopener">
          {formHref ? '선택한 작업 열기' : '작업 이력 보기'} (새 탭)
        </a>
      )}
      {reviewHref && (
        <a className="ui-button-link" href={reviewHref} target="_blank" rel="noopener">
          건물 검수 페이지 (새 탭)
        </a>
      )}
      {locked && navigate && <small>검토 중에는 새 탭에서 이력을 확인할 수 있습니다.</small>}
    </nav>
  );
}
