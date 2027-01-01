import { selectBackgroundFringe } from '../../../gui/ui/character_animation/palette/selectBackgroundFringe.mjs';

export function cleanResult({width, height, data}, settings) {
  const {brightness, maxChroma, keepColors} = settings.fringe;
  const keep = new Set(keepColors.map(color => parseInt(color, 16)));
  const cellWidth = settings.width, cellHeight = settings.height;
  if (width !== cellWidth * settings.columns || height !== cellHeight * settings.rows)
    throw Error('시트와 셀 크기 불일치');
  const mask = selectBackgroundFringe({
    width, height, cellWidth, cellHeight, brightness, maxChroma,
    visible: i => data[i * 4 + 3] !== 0,
    protectedAt: i => keep.has(data.readUIntBE(i * 4, 3)),
    colorAt: i => data.subarray(i * 4, i * 4 + 3),
  });
  const output = Buffer.from(data);
  const counts = Array(settings.columns * settings.rows).fill(0);
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    const column = Math.floor((i % width) / cellWidth);
    const row = Math.floor(i / width / cellHeight);
    counts[row * settings.columns + column]++;
    output.fill(0, i * 4, i * 4 + 4);
  }
  // 저장 전에 선택 외부의 투명 픽셀 RGB까지 보존됐는지 독립 대조한다.
  for (let i = 0; i < mask.length; i++) {
    const expected = mask[i] ? 0 : data.readUInt32BE(i * 4);
    if (output.readUInt32BE(i * 4) !== expected) throw Error('선택 영역 검증 실패');
  }
  return {output, verification: {counts, removed: counts.reduce((a,b) => a+b, 0), outsideChanged: 0}};
}
