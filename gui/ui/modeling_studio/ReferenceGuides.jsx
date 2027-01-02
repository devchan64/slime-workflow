import React, { useState } from 'react';

const views = ['정면', '앞사선', '측면', '뒤사선', '후면'];
const face = { title: '얼굴', field: 'faceGuides', height: 414,
  lines: ['외곽', '턱선', '눈꺼풀', '코', '입', '귀', '눈썹', '홍채'] };
const body = { title: '전신', field: 'bodyGuides', height: 620,
  lines: ['두상', '목·어깨', '위팔·몸통', '하완·허리', '손·골반', '허벅지', '무릎·종아리', '발목·발'] };
const backgrounds = ['원화', '모델'];
const allLines = face.lines.map((_, index) => index);

// 검수 시트의 첫 두 행은 원화와 모델, 나머지는 투명한 부위별 목표선이다.
function SheetPair({ sheet, source, scores, view, setView }) {
  const [visible, setVisible] = useState(allLines);
  const [opacity, setOpacity] = useState(90);
  const [zoom, setZoom] = useState(1);
  const tile = row => ({
    backgroundImage: "var(--guide-sheet)",
    backgroundSize: views.length * 100 + '% ' + (backgrounds.length + sheet.lines.length) * 100 + '%',
    backgroundPosition: view * 100 / (views.length - 1) + '% ' +
      row * 100 / (backgrounds.length + sheet.lines.length - 1) + '%',
  });
  return <>
    <div className="guide-tools">
      {views.map((name, index) => <button type="button" key={name} aria-pressed={view === index}
        onClick={() => setView(index)}>{name}</button>)}
    </div>
    <div className="guide-tools">
      {sheet.lines.map((name, index) => <label key={name}><input type="checkbox"
        checked={visible.includes(index)} onChange={event => setVisible(event.target.checked
          ? [...visible, index] : visible.filter(value => value !== index))} /> {name} {scores && <strong>{scores[view][index].toFixed(1)}%</strong>}</label>)}
      <button type="button" onClick={() => setVisible(visible.length ? [] : allLines)}>
        {visible.length ? '모두 숨기기' : '모두 표시'}</button>
    </div>
    <div className="guide-tools">
      <label>선 농도 <input type="range" min="0" max="100" value={opacity}
        onChange={event => setOpacity(Number(event.target.value))} /> {opacity}%</label>
      <label>확대 <input type="range" min="1" max="3" step=".25" value={zoom}
        onChange={event => setZoom(Number(event.target.value))} /> {zoom}배</label>
    </div>
    {scores && <p>전신 높이 구간별 윤곽 일치율 · 양방향 거리 2px 이내 · 414×620 기준</p>}
    <div className="guide-scroll" tabIndex={0}>
      <div className="guide-pair" style={{ "--guide-sheet": "url(" + source + ")", width: zoom * 100 + '%' }}>
        {backgrounds.map((label, row) => <figure key={label}>
          <figcaption>{views[view]} · {label}</figcaption>
          <div style={{ ...tile(row), aspectRatio: 414 / sheet.height }}>
            {visible.map(index => <span key={index} style={{ ...tile(index + backgrounds.length), opacity: opacity / 100 }} />)}
          </div>
        </figure>)}
      </div>
    </div>
  </>;
}

export default function ReferenceGuides({ review, prefix }) {
  const options = [body, face].filter(item => review[item.field]);
  const [sheet, setSheet] = useState(options[0]);
  const [view, setView] = useState(0);
  const faceScores = review.faceOutlineScores;
  return <details open className="reference-guides">
    <summary>원화 구조선 · {review.reviewId}</summary>
    <div className="guide-tools">{options.map(item => <button type="button" key={item.field}
      aria-pressed={item === sheet} onClick={() => setSheet(item)}>{item.title}</button>)}</div>
    <p>빨간 선은 원화에서 확인한 목표 위치입니다. 모델에 겹쳐 차이를 확인하세요.</p>
    {sheet === face && review.bodyGuides && !faceScores && <p>얼굴은 결합 전 두상 기준입니다.</p>}
    {sheet === face && faceScores && (
      <p>현재 메시 · {views[view]} 두상 외곽 <strong>{faceScores[view].toFixed(2)}%</strong> · 양방향 2px 이내 · 414×414 기준. 이목구비 내부선은 점수에서 제외합니다.</p>
    )}
    <SheetPair view={view} setView={setView} scores={sheet === body ? review.guideScores : null} key={sheet.field} sheet={sheet} source={prefix + review[sheet.field]} />
    {sheet === face && review.faceContours && (
      <details>
        <summary>얼굴 원화 등고선 · 정면과 후면</summary>
        <p>원화에서 추정한 상대 깊이입니다. 왼쪽은 정면, 오른쪽은 후면입니다.</p>
        <img src={prefix + review.faceContours} alt="얼굴 정면 및 후면 원화의 상대 깊이 등고선" />
      </details>
    )}
  </details>;
}
