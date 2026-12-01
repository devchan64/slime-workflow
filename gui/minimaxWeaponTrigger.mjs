export function weaponTriggerPrompt(prompt, weaponEnabled) {
  const text = prompt.trim();
  const lines = text.split(/\r?\n/);
  const hasTrigger = weaponEnabled && /^BUNNY$/i.test(lines[0].trim());
  const body = hasTrigger ? lines.slice(1).join('\n') : text;
  const invalid = /bunny|버니/i.test(body);
  return {prompt: weaponEnabled && !hasTrigger && !invalid ? `BUNNY\n\n${text}` : text, invalid};
}
