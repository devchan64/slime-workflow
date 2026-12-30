const referenceShortEdge = 2048;
const referenceCanvasMultiple = 32;
export const maximumArtBytes = 3_000_000;
const artImageSizes = new WeakMap();

// Diffusers와 같이 정확히 절반이면 짝수 배수 쪽으로 반올림한다.
function normalizedReferenceSide(length, scale) {
  const units = length * scale / referenceCanvasMultiple;
  const lower = Math.floor(units);
  const rounded = units - lower === 0.5 && lower % 2 === 0 ? lower : Math.round(units);
  return rounded * referenceCanvasMultiple;
}

// 공용 PNG 검증을 통과한 파일의 IHDR만 읽는다. 전송에는 같은 File을 그대로 사용한다.
export async function inspectArtReference(file) {
  const header = new DataView(await file.slice(0, 26).arrayBuffer());
  const width = header.getUint32(16);
  const height = header.getUint32(20);
  if (![2, 6].includes(header.getUint8(25))) throw new Error("RGB 또는 RGBA PNG 원화를 선택하세요.");
  if (!width || !height || Math.max(width, height) > 4 * Math.min(width, height)) {
    throw new Error("원화 종횡비는 1:4~4:1이어야 합니다.");
  }
  const scale = referenceShortEdge / Math.min(width, height);
  const size = `원본 ${width}×${height} · 모델 참조 예상 ${normalizedReferenceSide(width, scale)}×${normalizedReferenceSide(height, scale)}`;
  artImageSizes.set(file, size);
  return size;
}

export function describeArtReference(file, index) {
  return [`<Picture ${index + 1}>`, file?.name, artImageSizes.get(file)].filter(Boolean).join(" · ");
}
