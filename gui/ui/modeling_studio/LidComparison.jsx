import React, { useState } from 'react';
import { executeStudioCommand, studioCommandNames } from './studioClient.mjs';

import { sourceReview, stage, strengths, labels, percent, average, comparisonReviewId, regressionDetails, verifiedRows } from './LidComparison.mjs';

export default function LidComparison({ project, reviews, busy, perform }) {
  const [rows, setRows] = useState([]);
  const [running, setRunning] = useState(false);
  const available = reviews?.some(item => item.id === sourceReview);
  const hasBaseline = reviews?.some(item => item.id === comparisonReviewId);
  function compare() {
    perform(async () => {
      setRunning(true);
      setRows([]);
      try {
        const result = await executeStudioCommand(studioCommandNames.replayHead, {
          project, stage, eyeStrength: strengths, ...(hasBaseline ? {comparisonReviewId} : {}),
        });
        setRows(verifiedRows(result, hasBaseline));
      } finally {
        setRunning(false);
      }
    });
  }
  return (
    <details className="studio-diagnostics">
      <summary>눈꺼풀 강도 비교</summary>
      <p>{available
        ? 'r27.86에서 네 가지 강도를 비교합니다. 현재 모델과 등록본은 변경되지 않습니다.'
        : '비교하려면 이 프로젝트에 r27.86 안구 간격 검수본이 필요합니다.'}</p>
      <button type="button" disabled={!available || busy || running} onClick={compare}>
        {running ? '비교 중…' : '네 가지 강도 비교'}
      </button>
      <span role="status">{running ? ' 남은 시간과 완료 시각을 계산 중입니다.' :
        available && rows.length ? ' 8방향과 개폐 13자세 검사 완료' : ''}</span>
      {available && rows.length > 0 && <>
        <div className="studio-table-wrap">
          <table>
            <caption>원화와의 겹침률 · 눈은 정면과 양쪽 사선의 여섯 영역 평균</caption>
            <thead><tr><th>강도</th><th>두상</th><th>안구 노출</th><th>속눈썹 제외</th><th>눈구석</th></tr></thead>
            <tbody>{rows.map(row => <tr key={row.eyeStrength}>
              <th scope="row">{row.eyeStrength}</th>
              <td>{percent(row.meanIoU)}{!row.silhouettePassed && ' 하한 미달'}</td>
              <td>{percent(average(row.openings.map(eye => eye.iou)))}</td>
              <td>{percent(average(row.openings.map(eye => eye.noLashesIoU)))}</td>
              <td>{percent(average(row.openings.map(eye => eye.cornerIoU)))}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <div className="studio-table-wrap">
          <table>
            <caption>눈구석 겹침률 · 화면 기준 좌우</caption>
            <thead><tr><th>위치</th>{strengths.map(value => <th key={value}>{value}</th>)}</tr></thead>
            <tbody>{labels.map((label, i) => <tr key={label}>
              <th scope="row">{label}</th>
              {rows.map(row => <td key={row.eyeStrength}>{percent(row.openings[i].cornerIoU)}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
        {hasBaseline ? <>
          <p>r27.87보다 겹침률이 낮아지거나 깊이·경사 오차가 커진 항목입니다. 작은 수치 차이도 포함합니다.</p>
          {rows.map(row => {
            const issues = regressionDetails(row.comparison);
            return <details key={row.eyeStrength}>
              <summary>강도 {row.eyeStrength} · 퇴행 {issues.length}건</summary>
              {issues.length > 0 && <div className="studio-table-wrap">
                <table>
                  <caption>강도 {row.eyeStrength}의 국소 변화</caption>
                  <thead><tr><th>위치</th><th>항목</th><th>r27.87</th><th>후보</th></tr></thead>
                  <tbody>{issues.map(issue => <tr key={issue.location + issue.name}>
                    <th scope="row">{issue.location}</th><td>{issue.name}</td>
                    <td>{issue.before}</td><td>{issue.after}</td>
                  </tr>)}</tbody>
                </table>
              </div>}
            </details>;
          })}
        </> : <p>r27.87 검수본이 없어 국소 퇴행은 검사하지 않았습니다.</p>}
      </>}
    </details>
  );
}
