// 기존 검수 모드 0~4와 영상 출력의 기본값 0을 유지한다.
export const guideMode = Object.freeze({
  zebra: 5, matcap: 6, depth: 7, mean: 8, gaussian: 9, maximum: 10, minimum: 11, monochrome: 12,
});
export const orbitDistance = 10;
export const guideSettings = {
  lightYaw: { label: '광원 좌우', min: -90, max: 90, step: 5, initial: -45, unit: '°' },
  lightPitch: { label: '광원 높이', min: -90, max: 90, step: 5, initial: 35, unit: '°' },
  fillLight: { label: '보조광', min: 0, max: 60, step: 1, initial: 9, unit: '%' },
  stripes: { label: '줄무늬 밀도', min: 2, max: 32, step: 1, initial: 10 },
  angle: { label: '기울기', min: 0, max: 180, step: 5, initial: 0, unit: '°' },
  gloss: { label: '광택', min: 1, max: 10, step: 1, initial: 5 },
  span: { label: '깊이 범위 ±', min: 5, max: 200, step: 5, initial: 35, unit: ' cm' },
  offset: { label: '중심 이동', min: -100, max: 100, step: 1, initial: 0, unit: ' cm' },
  sensitivity: { label: '곡률 감도', min: 1, max: 20, step: 1, initial: 5 },
};
const curvatureControls = ['sensitivity'];
export const surfaceGuides = {
  [guideMode.monochrome]: {
    label: '단색 음영', controls: ['lightYaw', 'lightPitch', 'fillLight'],
    hint: '색과 노멀맵을 제외한 표면입니다. 광원을 좌우로 옮겨 돌출과 함몰을 비교하세요.',
  },
  [guideMode.zebra]: {
    label: '제브라', controls: ['stripes', 'angle'],
    hint: '회전하면서 줄이 급히 꺾이거나 물결치는 곳을 확인하세요.',
  },
  [guideMode.matcap]: {
    label: 'MatCap', controls: ['gloss'],
    hint: '반사광이 좁게 끊기거나 움푹 들어간 곳을 확인하세요.',
  },
  [guideMode.depth]: {
    label: '깊이', controls: ['span', 'offset'],
    hint: '검정은 먼 곳, 흰색은 가까운 곳입니다. 중심을 높이면 기준면이 카메라 쪽으로 이동합니다.',
  },
  [guideMode.mean]: {
    label: '평균 곡률', controls: curvatureControls, hint: '파랑은 오목, 회색은 평균 0 부근, 주황은 볼록입니다.',
  },
  [guideMode.gaussian]: {
    label: '가우스 곡률', controls: curvatureControls, hint: '파랑은 안장형, 회색은 평면·원통형, 주황은 돔·그릇형입니다.',
  },
  [guideMode.maximum]: {
    label: '최대 주곡률', controls: curvatureControls, hint: '두 주곡률 중 큰 값입니다. 짧은 선은 해당 방향을 나타냅니다.',
  },
  [guideMode.minimum]: {
    label: '최소 주곡률', controls: curvatureControls, hint: '두 주곡률 중 작은 값입니다. 짧은 선은 해당 방향을 나타냅니다.',
  },
};
export const guideDefaults = Object.fromEntries(
  Object.entries(guideSettings).map(([key, setting]) => [key, setting.initial]),
);

export function guideUniforms(settings = {}) {
  const values = { ...guideDefaults, ...settings };
  const yaw = values.lightYaw * Math.PI / 180;
  const pitch = values.lightPitch * Math.PI / 180;
  return {
    studioLightX: Math.sin(yaw) * Math.cos(pitch),
    studioLightY: Math.sin(pitch),
    studioLightZ: Math.cos(yaw) * Math.cos(pitch),
    studioFillLight: values.fillLight / 100,
    studioStripeCount: values.stripes,
    studioStripeAngle: values.angle * Math.PI / 180,
    studioGloss: values.gloss,
    studioDepthCenter: orbitDistance - values.offset / 100,
    studioDepthSpan: values.span / 100,
    studioSensitivity: values.sensitivity / 100,
  };
}

// 직교 카메라의 뷰 공간에서 위치와 기하 법선의 미분을 접평면 기저로 옮긴다.
// 메시 바깥을 향하는 법선을 기준으로 볼록한 구의 두 주곡률이 양수가 된다.
export const guideShader = `
uniform float studioLightX, studioLightY, studioLightZ, studioFillLight;
uniform float studioStripeCount, studioStripeAngle, studioGloss;
uniform float studioDepthCenter, studioDepthSpan, studioSensitivity;

vec3 studioBend(vec3 p, vec3 n, int mode) {
  vec3 dx = dFdx(p), dy = dFdy(p);
  vec3 nx = dFdx(n), ny = dFdy(n);
  vec3 u = dx / max(length(dx), 1e-9);
  vec3 v = cross(n, u);
  float scaleY = dot(dy, v);
  if (abs(scaleY) < 1e-9 || length(dx) < 1e-9) return vec3(0.35);
  vec3 du = nx / length(dx);
  vec3 dv = (ny - du * dot(dy, u)) / scaleY;
  float a = dot(du, u), c = dot(dv, v);
  float b = 0.5 * (dot(du, v) + dot(dv, u));
  float meanK = 0.5 * (a + c);
  float spread = length(vec2(0.5 * (a - c), b));
  float k = meanK;
  if (mode == ${guideMode.gaussian}) {
    float productK = a * c - b * b;
    k = sign(productK) * sqrt(abs(productK));
  }
  bool principal = mode == ${guideMode.maximum} || mode == ${guideMode.minimum};
  if (principal) k += mode == ${guideMode.maximum} ? spread : -spread;
  vec3 tint = k < 0.0 ? vec3(0.012,0.22,0.97) : vec3(1.0,0.145,0.015);
  vec3 color = mix(vec3(0.36), tint, 1.0 - exp(-abs(k) * studioSensitivity));
  if (principal && spread * studioSensitivity > 0.04) {
    float theta = 0.5 * atan(2.0*b, a-c);
    if (mode == ${guideMode.minimum}) theta += 1.570796327;
    vec2 dir = (u * cos(theta) + v * sin(theta)).xy;
    vec2 pixel = mod(gl_FragCoord.xy, 22.0) - 11.0;
    if (length(dir) > 0.2) {
      dir = normalize(dir);
      float distanceToLine = length(pixel - dir * clamp(dot(pixel,dir), -6.0, 6.0));
      color *= mix(0.09, 1.0, smoothstep(0.45, 1.45, distanceToLine));
    }
  }
  return color;
}

vec3 studioSurfaceGuide(vec3 p, vec3 n, int mode) {
  if (mode == ${guideMode.monochrome}) {
    // 카메라 기준 광원을 사용해 모델 회전과 무관하게 같은 방향에서 비춘다.
    vec3 keyDirection = vec3(studioLightX, studioLightY, studioLightZ);
    float lambert = max(dot(n, keyDirection), 0.0);
    return vec3(mix(studioFillLight, 0.88, lambert));
  }
  vec3 reflection = reflect(vec3(0.0,0.0,-1.0), n);
  if (mode == ${guideMode.zebra}) {
    float phase = dot(reflection.xy, vec2(cos(studioStripeAngle), sin(studioStripeAngle))) * studioStripeCount * 3.14159265;
    float width = max(0.01, fwidth(phase));
    float band = smoothstep(-width, width, sin(phase));
    return vec3(mix(0.014, 0.92, band));
  }
  if (mode == ${guideMode.matcap}) {
    vec2 uv = n.xy;
    float highlight = exp(-pow(abs(uv.x + 0.32 + 0.33*uv.y), 2.0) * studioGloss * 12.0);
    float light = 0.07 + 0.34 * max(0.0,n.z) + 0.13 * uv.y;
    return vec3(0.78,0.86,0.98) * max(0.03, light) + vec3(0.66 * highlight + 0.27 * pow(1.0-abs(n.z), 3.0));
  }
  if (mode == ${guideMode.depth}) {
    return vec3(clamp(0.5 + (studioDepthCenter + p.z) / (2.0 * studioDepthSpan), 0.0, 1.0));
  }
  return studioBend(p, n, mode);
}
`;
