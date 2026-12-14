// Anchor-relative frame bounds include transparent padding and anchors outside the crop.
// Fit the whole sequence once so a changing pose cannot cause camera jitter.
export function fitBattlePreview(actors, width, height, ground, margin = 12) {
  let top = 0, bottom = 0, radius = 0;
  for (const { x, mirror, travel, sheets } of actors) {
    for (const { frames, scale } of sheets) {
      for (const { anchor, rect } of frames) {
        top = Math.max(top, anchor.y * scale);
        bottom = Math.max(bottom, (rect.height - anchor.y) * scale);
        const dx = (mirror ? -1 : 1) * scale;
        for (const edge of [-anchor.x, rect.width - anchor.x]) {
          const offset = x - width / 2 + edge * dx;
          radius = Math.max(radius, Math.abs(offset + travel[0]), Math.abs(offset + travel[1]));
        }
      }
    }
  }
  const scale = Math.min(1, (width / 2 - margin) / radius, (height - 2 * margin) / (top + bottom));
  return {
    scale,
    ground: Math.max(margin + top * scale, Math.min(ground, height - margin - bottom * scale)),
    positions: actors.map(({ x }) => width / 2 + (x - width / 2) * scale),
  };
}
