export const MOTION_REPAIR_TRIGGER = 'bunny_crisp_motion';
export function ref2vaFinalPrompt(prompt, enabled) {
  const value = prompt.trim();
  if (!enabled || /\bbunny_crisp_motion\b/i.test(value)) return value;
  return value ? `${value}\n\n${MOTION_REPAIR_TRIGGER}` : value;
}
