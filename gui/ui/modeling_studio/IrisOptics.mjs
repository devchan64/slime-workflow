import { DataTexture, LinearFilter, Vector3 } from 'three';

// r27.63의 구형 안구 정점색을 정면에 투영한다. 얼굴 텍스처나 눈꺼풀은 섞지 않는다.
const size = 256;
const halfSpan = 0.69;
const irisHeight = 0.66;
// r27.333 측면 비교용 깊이만 바꾸고 정면 배율과 구형 안구는 유지한다.
const insetIrisHeight = 0.53;
const refractionRatio = 0.63;
const irisRadius = 9.9 / 21.1;
// 두 눈에 같은 값을 쓴다. 회전 본 기준의 관찰 방향에만 의존한다.
const obliqueStretch = 0.13;
const obliqueOffset = -0.004;
const profileOffset = 0.06;
const tolerance = 0.001;
const minCoverage = 0.99;
const textureSpan = 2 * halfSpan;
const disposeEvent = 'dispose';

function rasterTriangle(data, xy, color, a, b, c) {
  const ax = xy[2 * a],
    ay = xy[2 * a + 1];
  const bx = xy[2 * b],
    by = xy[2 * b + 1];
  const cx = xy[2 * c],
    cy = xy[2 * c + 1];
  const det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy);
  if (Math.abs(det) < 1e-9) return;
  const left = Math.max(0, Math.ceil(Math.min(ax, bx, cx)));
  const right = Math.min(size - 1, Math.floor(Math.max(ax, bx, cx)));
  const bottom = Math.max(0, Math.ceil(Math.min(ay, by, cy)));
  const top = Math.min(size - 1, Math.floor(Math.max(ay, by, cy)));
  for (let y = bottom; y <= top; y++) {
    for (let x = left; x <= right; x++) {
      const u = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det;
      const v = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det;
      const w = 1 - u - v;
      if (Math.min(u, v, w) < -1e-6) continue;
      const offset = (y * size + x) * 4;
      for (let channel = 0; channel < 3; channel++) {
        const value =
          u * color.getComponent(a, channel) +
          v * color.getComponent(b, channel) +
          w * color.getComponent(c, channel);
        data[offset + channel] = Math.round(255 * Math.max(0, Math.min(1, value)));
      }
      data[offset + 3] = 255;
    }
  }
}

export function projectIris(geometry) {
  const { position, color } = geometry?.attributes ?? {};
  const index = geometry?.index;
  if (!index || !position || !color || position.count !== color.count || color.itemSize < 3) return null;
  geometry.computeBoundingSphere();
  const { center, radius } = geometry.boundingSphere;
  if (!(radius > 0)) return null;
  const xy = new Float32Array(position.count * 2);
  const point = new Vector3();
  for (let i = 0; i < position.count; i++) {
    point.fromBufferAttribute(position, i).sub(center).divideScalar(radius);
    if (Math.abs(point.length() - 1) > tolerance) return null;
    xy[2 * i] = (point.x / textureSpan + 0.5) * size - 0.5;
    xy[2 * i + 1] = (point.y / textureSpan + 0.5) * size - 0.5;
  }
  const data = new Uint8Array(size * size * 4);
  for (let i = 0; i < index.count; i += 3) {
    const a = index.getX(i),
      b = index.getX(i + 1),
      c = index.getX(i + 2);
    if (Math.min(position.getZ(a), position.getZ(b), position.getZ(c)) < center.z) continue;
    rasterTriangle(data, xy, color, a, b, c);
  }
  let covered = 0;
  for (let i = 3; i < data.length; i += 4) if (data[i]) covered++;
  if (covered < size * size * minCoverage) return null;
  const texture = new DataTexture(data, size, size);
  texture.minFilter = texture.magFilter = LinearFilter;
  texture.needsUpdate = true;
  return { texture, center: center.clone() };
}

export function bindIris(material, geometry, uniforms) {
  const projection = projectIris(geometry);
  if (!projection) return;
  uniforms.map.value = projection.texture;
  uniforms.center.value = projection.center;
  uniforms.enabled.value = true;
  material.addEventListener(disposeEvent, () => projection.texture.dispose());
}

// 정면에서 원래 홍채 반경을 유지하도록 굴절 광선의 평면 교점을 기준으로 배율을 정한다.
const z = Math.sqrt(1 - irisRadius ** 2);
const bend = refractionRatio * z - Math.sqrt(1 - (refractionRatio * irisRadius) ** 2);
const planeScale = 1 + (bend * (irisHeight - z)) / (bend * z - refractionRatio);
export const irisVertex = `
  mat3 eyeToView = mat3(modelViewMatrix);
  #ifdef USE_SKINNING
    eyeToView = eyeToView * mat3(skinMatrix);
  #endif
  vec3 eyeSight = isOrthographic ? vec3(0.0, 0.0, 1.0) : -mvPosition.xyz;
  studioEyeView = eyeSight * eyeToView;
  studioEyeOffset = position - studioEyeCenter;
`;
export const irisVaryings = 'varying vec3 studioEyeView; varying vec3 studioEyeOffset;\n';
export const irisFragment = `
  uniform sampler2D studioIrisMap;
  uniform bool studioIrisEnabled;
  uniform bool studioInsetIris;
  vec3 studioIris(vec3 original, vec3 n, vec3 viewRay) {
    vec3 ray = refract(-viewRay, n, ${refractionRatio});
    float depth = n.z - (studioInsetIris ? ${insetIrisHeight} : ${irisHeight});
    float distanceToPlane = depth / max(-ray.z, 0.0001);
    vec2 uv = vec2(0.5) + (n.xy + distanceToPlane * ray.xy) / ${planeScale * textureSpan};
    float oblique = 1.0 - smoothstep(0.80, 0.99, viewRay.z);
    uv = mix(vec2(0.5) + n.xy / ${textureSpan}, uv, oblique);
    vec2 axis = viewRay.xy / max(length(viewRay.xy), 0.0001);
    float profile = 1.0 - smoothstep(0.0, 0.55, abs(viewRay.z));
    float stretch = dot(uv - 0.5, axis) * ${obliqueStretch} * (1.0 - profile);
    float shift = mix(${obliqueOffset}, ${profileOffset}, profile);
    uv -= axis * (stretch + shift) * oblique;
    vec4 pigment = texture2D(studioIrisMap, uv);
    float edge = max(abs(uv.x - 0.5), abs(uv.y - 0.5));
    float weight = (1.0 - smoothstep(0.44, 0.5, edge)) * smoothstep(0.0, 0.04, depth);
    return mix(original, pigment.rgb, smoothstep(0.0, 0.10, oblique) * weight * pigment.a * step(0.0001, -ray.z));
  }
`;
