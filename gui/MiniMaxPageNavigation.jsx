import React from 'react';

export function MiniMaxPageNavigation({navigate,locked,reviewHref,historyHref}){
  return <nav className="generator-section-navigation" aria-label="생성기 페이지 이동">
    <span aria-current="page">생성기 입력폼</span>
    {historyHref && <a href={historyHref} target="_blank" rel="noopener">생성기 생성이력 (새 탭)</a>}
    {navigate && <button type="button" disabled={locked} onClick={()=>navigate('history')}>현재 탭에서 이력 보기</button>}
    {reviewHref && <a href={reviewHref} target="_blank" rel="noopener">건물 검수 페이지 (새 탭)</a>}
    {locked && navigate && <small>검토 중에는 새 탭에서 이력을 확인할 수 있습니다.</small>}
  </nav>;
}
