import React from 'react';
import { headTransform, profileDefaults, guide, heights, crop, guideViews, guideKey, rearKey, sideKey, sideBodyKey, ranges, bodyFit, headFit } from './SideProfile.mjs';

const pngPrefix = 'data:image/png;base64,';
const sliders = [
  ['body', '전신 원화', '%'], ['head', '두상 원화', '%'],
  ['lines', '가이드선', '%'], ['horizontal', '앞뒤', ' mm'],
  ['vertical', '상하', ' mm'], ['scale', '두상 배율', '%'],
];

export function ProfileTools({ settings, update, choose, estimate, depthAvailable }) {
  const key = guideKey(settings);
  const view = guideViews[key];
  const oblique = view.angle == null;
  return <div className="studio-row">
    <button onClick={() => choose(key, true)}>{estimate ? '자동 탐색값 복원' : '기본 정렬'}</button>
    {estimate && <strong>{estimate.provisional ? '잠정' : '추정'} {estimate.angle}° · IoU {(100 * estimate.iou).toFixed(2)}%
      {' · '}근접 범위 {estimate.nearDegrees.join('–')}°{estimate.uncertain && ' · 각도 불확실'}</strong>}
    {oblique && <label>모델 회전
      <input type="range" min="-180" max="180" step="0.1" value={settings.angles?.[key] ?? 0}
        onChange={event => choose(key, false, event.target.valueAsNumber)} />
      {settings.angles?.[key] ?? 0}°
    </label>}
    {key === rearKey && <label>
      <input type="checkbox" checked={settings.extendNeck !== false}
        onChange={event => update({ ...settings, extendNeck: event.target.checked })} />
      목선 연결 등고선
    </label>}
    {key === rearKey && (depthAvailable ? <label>
      <input type="checkbox" checked={!!settings.depthView}
        onChange={event => update({ ...settings, depthView: event.target.checked })} />
      원화 깊이맵 보기
    </label> : <small>후면 깊이맵 검증 불가 · 연장선 숨김</small>)}
    {sliders.filter(([field]) => {
      if (field === 'lines') return key === rearKey || key === sideKey;
      if (field === 'body') return !view.head || key === sideKey;
      return field !== 'head' || view.head;
    }).map(([field, label, unit]) =>
      <label key={field}>{field === 'horizontal' && key !== sideKey ? '좌우' : label}
        <input type="range" min={ranges[field][0]} max={ranges[field][1]} value={settings[field]}
          onChange={event => update({ ...settings, [field]: event.target.valueAsNumber })} />
        {settings[field]}{unit}
      </label>)}
    <small>{oblique ? '사선 참고용 · 시점 미확정 · 얼굴과 전신 각도 별도 유지' :
      key === rearKey ? '초록은 목선 · 주황은 원화 등깊이선 · 파랑은 모델 깊이 경계' : view.label} · 회전 시 원화 유지</small>
  </div>;
}

// 480px 검수 좌표의 원화 중심을 두상 시트의 측면 칸으로 역변환한다.
const contour = 'M 390 105 C 407 149 407 190 398 215 C 386 250 390 264 420 291 Q 429 304 414 314 C 391 324 411 339 395 347 Q 394 348 394 355 C 395 365 383 363 382 383 Q 383 423 347 416 L 297 403';
const features = 'M315 187 Q365 157 394 196 M317 218 Q363 204 377 228 M324 222 Q346 263 365 255 L370 222 M355 216 Q350 249 362 256 M388 314 Q396 307 405 310 M365 340 Q368 345 395 347 M234 320 Q250 380 297 403';

export function ProfileLayer({ layer, review, settings, visible }) {
  const report = review.napeReview;
  const inner = report?.innerBoundary;
  const key = guideKey(settings);
  const view = guideViews[key];
  const center = report?.center ?? 218.5;
  const sheets = review.registeredSheets;
  if (!sheets?.[key]) return null;
  const shift = review.guideAngles?.estimates?.[key]?.offsetPx ?? 0;
  const bodyX = key === sideBodyKey ? 1000 : bodyFit.originX - view.width / 2 + (view.angle === 180 ? 1 : 0);
  const bodyY = key === sideBodyKey ? 0 : bodyFit.top;
  const dx = settings.horizontal / (1000 * bodyFit.metresPerPixel);
  const dy = -settings.vertical / (1000 * bodyFit.metresPerPixel);
  const bodyTransform = `translate(${bodyFit.originX + dx} ${bodyFit.top + dy}) scale(${settings.scale / 100}) translate(${-bodyFit.originX} ${-bodyFit.top})`;
  const origin = (bodyFit.originX - headFit.left) / headFit.scale;
  const rearSettings = { ...settings, horizontal: 0, vertical: 0, scale: 100 };
  const lines = (values, color) => values?.map((xs, index) =>
    <polyline key={index} fill="none" stroke={color} strokeWidth="2"
      points={xs.map((x, i) => [x, inner.rows[0] + i].join(',')).join(' ')} />);
  return <svg aria-hidden="true" width="100%" height="100%"
    style={{ position: 'absolute', inset: 0, pointerEvents: 'none', visibility: visible ? 'visible' : 'hidden' }}>
    <g ref={layer} data-rear={!!settings.rear} data-angle={String(view.angle ?? NaN)}>
      {key !== rearKey && key !== sideKey ?
        <g transform={view.head ? headTransform(settings) : bodyTransform}>
          <image href={pngPrefix + sheets[key]} width={view.width} height={view.height}
            x={shift + (view.head ? origin - (view.angle === 0 ? 220.5 : view.width / 2) : bodyX)}
            y={view.head ? 0 : bodyY} opacity={(view.head ? settings.head : settings.body) / 100} />
        </g> : settings.rear ? <>
        <g transform={headTransform(settings)}>
          <g transform={`translate(${origin - center} 0)`}>
            <image href={pngPrefix + (settings.depthView && review.sheetRegistration?.depthPreview || sheets[key])}
              width={view.width} height={view.height} opacity={settings.head / 100} />
            <g opacity={settings.lines / 100} fill="none" stroke="#008c5a" strokeWidth="2" strokeLinejoin="round">
              {settings.extendNeck !== false && report?.contours ? report.contours.map((path, index) =>
                <g key={index}>
                  <polyline points={path.observed.join(' ')} />
                  {path.depthLevel != null && path.extension.length > 1 &&
                    <polyline points={path.extension.join(' ')} stroke="#ff7624" />}
                </g>
              ) : lines(inner?.referenceLines, '#00b877')}
            </g>
          </g>
        </g>
        <g transform={headTransform(rearSettings)} opacity={settings.lines / 100}>
          <g transform={`translate(${origin - center} 0)`}>{lines(inner?.modelLines, '#245bff')}</g>
        </g>
      </> : <>
      <image x="1000" width="170" height="724" opacity={settings.body / 100} href={pngPrefix + sheets[sideBodyKey]} />
      <g transform={headTransform(settings)}>
        <image width={crop[2]} height={crop[3]} opacity={settings.head / 100} href={pngPrefix + sheets[sideKey]} />
        <g transform={`translate(${guide.origin.join(' ')}) scale(${1 / guide.scale}) translate(${-guide.center[0]} ${-guide.center[1]})`}
          opacity={settings.lines / 100} fill="none">
          {Object.values(heights).map(y => <path key={y} d={`M195 ${y} H440`} stroke="#44ddff" strokeWidth=".85" strokeDasharray="4 3" />)}
          <path d={features} stroke="#134dc0" strokeWidth="1.6" />
          <path d={contour} stroke="#fd315d" strokeWidth="1.8" />
        </g>
      </g>
      </>}
    </g>
    <g className="profile-reference-note">
      <rect x="10" y="42" width="204" height="28" rx="5" fill="#101f2b" />
      <text x="20" y="61" fill="white" fontSize="13">{view.label} · 참고용</text>
    </g>
  </svg>;
}
