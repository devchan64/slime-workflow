// 정적 PNG는 게임의 decoration 경로를 사용한다. Phaser 호출을 검수용 도형으로 수집한다.
const staticKind = 'decoration';
const reviewTexture = 'review-billboard';

export function renderBillboard(renderer, values, image, center, options) {
  const record = {
    ...values, kind: staticKind, textureKey: image.textureKey ?? reviewTexture, id: reviewTexture,
    position: options.reviewPosition ?? { column: 0, row: 0 },
  };
  const { screen } = renderer.resolveFieldSceneryPlacement(record, center, options);
  const { layers, graphics } = shadowCollector(options.reviewDepth !== undefined);
  const sprite = {
    height: image.height, flipX: false,
    setFlipX(value) { this.flipX = value; return this; },
    setData() { return this; },
    once() { return this; },
    setOrigin(x, y) { this.origin = { x, y }; return this; },
    setScale(scale) { this.scale = scale; return this; },
    setDepth(depth) { this.depth = depth; return this; },
  };
  const scene = {
    textures: { exists: key => key === record.textureKey },
    add: { graphics: () => graphics, image: () => sprite },
  };
  renderer.drawFieldSceneryObject(scene, record, screen, options.reviewDepth ?? 0, undefined, options);
  const width = image.width * sprite.scale;
  const height = image.height * sprite.scale;
  const left = screen.x - width * sprite.origin.x;
  const top = screen.y - height * sprite.origin.y;
  const points = layers.flatMap(layer => layer.points);
  const shadow = points.length ? {
    left: Math.min(...points.map(point => point.x)),
    right: Math.max(...points.map(point => point.x)),
    top: Math.min(...points.map(point => point.y)),
    bottom: Math.max(...points.map(point => point.y)),
  } : null;
  return { flipX: sprite.flipX, screen, width, height, left, top, layers, shadow };
}

export function shadowCollector(withDepth = true) {
  const layers = [];
  const graphics = {
    setDepth(depth) { this.depth = depth; return this; },
    fillStyle(color, alpha) { this.color = color; this.alpha = alpha; },
    fillPoints(points) {
      if (this.alpha > 0) layers.push({ ...(withDepth ? {depth:this.depth} : {}), color: this.color, alpha: this.alpha, points });
    },
  };
  return { layers, graphics };
}
