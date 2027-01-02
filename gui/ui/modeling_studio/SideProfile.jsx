import React from 'react';
import { headTransform, profileDefaults, guide, heights, crop, ranges } from './SideProfile.mjs';

const pngPrefix = 'data:image/png;base64,';
const sliders = [
  ['body', '전신 원화', '%'], ['head', '두상 원화', '%'],
  ['lines', '가이드선', '%'], ['horizontal', '앞뒤', ' mm'],
  ['vertical', '상하', ' mm'], ['scale', '두상 배율', '%'],
];

export function ProfileTools({ settings, update, focus }) {
  return <div className="studio-row">
    <button onClick={() => { update({ ...profileDefaults, body: 50, head: 0, lines: 0 }); focus(false); }}>전신 측면 맞춤</button>
    <button onClick={() => { if (!settings.head && !settings.lines) update({ ...settings, body: 20, head: 42, lines: 90 }); focus(true); }}>두상 측면 보기</button>
    <button onClick={() => { update(profileDefaults); focus(true); }}>두상 기본 정렬</button>
    {sliders.map(([key, label, unit]) =>
      <label key={key}>{label}
        <input type="range" min={ranges[key][0]} max={ranges[key][1]} value={settings[key]}
          onChange={event => update({ ...settings, [key]: event.target.valueAsNumber })} />
        {settings[key]}{unit}
      </label>)}
    <small>회전 시 측면 원화 유지 · 원화와 선은 불투명도 · 앞뒤와 상하는 두상에만 적용</small>
  </div>;
}

// 480px 검수 좌표의 원화 중심을 두상 시트의 측면 칸으로 역변환한다.
const contour = 'M 390 105 C 407 149 407 190 398 215 C 386 250 390 264 420 291 Q 429 304 414 314 C 391 324 411 339 395 347 Q 394 348 394 355 C 395 365 383 363 382 383 Q 383 423 347 416 L 297 403';
const features = 'M315 187 Q365 157 394 196 M317 218 Q363 204 377 228 M324 222 Q346 263 365 255 L370 222 M355 216 Q350 249 362 256 M388 314 Q396 307 405 310 M365 340 Q368 345 395 347 M234 320 Q250 380 297 403';

export function ProfileLayer({ layer, review, settings, visible }) {
  return <svg aria-hidden="true" width="100%" height="100%"
    style={{ position: 'absolute', inset: 0, pointerEvents: 'none', visibility: visible ? 'visible' : 'hidden' }}>
    <g ref={layer}>
      <svg x="1000" width="170" height="724" viewBox="1000 0 170 724" overflow="hidden" opacity={settings.body / 100}>
        <image href={pngPrefix + review.sideBodySheet} width="2172" height="724" />
      </svg>
      <g transform={headTransform(settings)}>
        <svg width={crop[2]} height={crop[3]} viewBox={crop.join(' ')} overflow="hidden" opacity={settings.head / 100}>
          <image href={pngPrefix + review.sideHeadSheet} width="2172" height="724" />
        </svg>
        <g transform={`translate(${guide.origin.join(' ')}) scale(${1 / guide.scale}) translate(${-guide.center[0]} ${-guide.center[1]})`}
          opacity={settings.lines / 100} fill="none">
          {Object.values(heights).map(y => <path key={y} d={`M195 ${y} H440`} stroke="#44ddff" strokeWidth=".85" strokeDasharray="4 3" />)}
          <path d={features} stroke="#134dc0" strokeWidth="1.6" />
          <path d={contour} stroke="#fd315d" strokeWidth="1.8" />
        </g>
      </g>
    </g>
    <g className="profile-reference-note">
      <rect x="10" y="42" width="204" height="28" rx="5" fill="#101f2b" />
      <text x="20" y="61" fill="white" fontSize="13">측면 참고용 · 두상 측면 보기로 복귀</text>
    </g>
  </svg>;
}
