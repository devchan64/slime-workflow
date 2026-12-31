export type EasingType =
  | 'linear'
  | 'easeIn'
  | 'easeOut'
  | 'easeInOut'
  | 'easeInBack'
  | 'easeOutBack'
  | 'easeInOutBack'
  | 'easeOutBounce'
  | 'easeOutElastic'
  | 'step';

export interface EasingMetadata {
  id: EasingType;
  label: string;
  shortLabel: string;
}

export const EASING_LIST: readonly EasingMetadata[] = [
  { id: 'linear', label: 'Linear', shortLabel: 'Linear' },
  { id: 'easeIn', label: 'Ease In (Cubic)', shortLabel: 'In' },
  { id: 'easeOut', label: 'Ease Out (Cubic)', shortLabel: 'Out' },
  { id: 'easeInOut', label: 'Ease In-Out (Cubic)', shortLabel: 'In-Out' },
  { id: 'easeInBack', label: 'Anticipate (Back In)', shortLabel: 'Back In' },
  { id: 'easeOutBack', label: 'Overshoot (Back Out)', shortLabel: 'Overshoot' },
  { id: 'easeInOutBack', label: 'Back In-Out', shortLabel: 'Back IO' },
  { id: 'easeOutBounce', label: 'Bounce Out', shortLabel: 'Bounce' },
  { id: 'easeOutElastic', label: 'Elastic Spring', shortLabel: 'Elastic' },
  { id: 'step', label: 'Step (Hold)', shortLabel: 'Step' },
];

export const VALID_EASING_TYPES = new Set<string>(EASING_LIST.map((e) => e.id));

export function isValidEasing(value: unknown): value is EasingType {
  return typeof value === 'string' && VALID_EASING_TYPES.has(value);
}

/**
 * Evaluates a normalized easing curve for t in [0, 1].
 */
export function evaluateEasing(type: EasingType, rawT: number): number {
  const t = Math.max(0, Math.min(1, rawT));
  const c1 = 1.70158;
  const c2 = c1 * 1.525;
  const c3 = c1 + 1;

  switch (type) {
    case 'linear':
      return t;
    case 'easeIn':
      return t * t * t;
    case 'easeOut':
      return 1 - Math.pow(1 - t, 3);
    case 'easeInOut':
      return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    case 'easeInBack':
      return c3 * t * t * t - c1 * t * t;
    case 'easeOutBack':
      return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
    case 'easeInOutBack':
      return t < 0.5
        ? (Math.pow(2 * t, 2) * ((c2 + 1) * 2 * t - c2)) / 2
        : (Math.pow(2 * t - 2, 2) * ((c2 + 1) * (t * 2 - 2) + c2) + 2) / 2;
    case 'easeOutBounce': {
      const n1 = 7.5625;
      const d1 = 2.75;
      if (t < 1 / d1) {
        return n1 * t * t;
      } else if (t < 2 / d1) {
        const u = t - 1.5 / d1;
        return n1 * u * u + 0.75;
      } else if (t < 2.5 / d1) {
        const u = t - 2.25 / d1;
        return n1 * u * u + 0.9375;
      } else {
        const u = t - 2.625 / d1;
        return n1 * u * u + 0.984375;
      }
    }
    case 'easeOutElastic': {
      if (t === 0 || t === 1) return t;
      const c4 = (2 * Math.PI) / 3;
      return Math.pow(2, -10 * t) * Math.sin((t * 10 - 0.75) * c4) + 1;
    }
    case 'step':
      return t >= 1 ? 1 : 0;
    default:
      return t;
  }
}

/**
 * Generates an SVG path string (viewBox 0 0 40 24) visualizing an easing curve.
 */
export function getEasingSvgPath(type: EasingType, width = 40, height = 24, pad = 4): string {
  const samples = 20;
  const innerW = width - pad * 2;
  const innerH = height - pad * 2;
  const pts: string[] = [];

  for (let i = 0; i <= samples; i++) {
    const t = i / samples;
    const v = evaluateEasing(type, t);
    const x = pad + t * innerW;
    // Clamp slightly to keep overshoot/elastic curves readable inside the box
    const clampedV = Math.max(-0.22, Math.min(1.22, v));
    const y = height - pad - clampedV * innerH;
    pts.push(`${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`);
  }

  return pts.join(' ');
}
