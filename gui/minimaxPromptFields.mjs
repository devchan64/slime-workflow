import { videoFrameMode } from './generationProposalIds.mjs';
const labels = ['integrated_multimodal_description', 'overall_soundscape', 'non_diegetic_music'];
const alignmentLine =
  /^How the reference pictures align with the target video: Picture 1 is the first frame at 0\.00 seconds; Picture 2 is the final frame at [\d.]+ seconds\.\n\n|^For the target video, Picture 1 is the first frame at 0\.00 seconds\.\n\n|^For the target video, Picture 1 is the final frame at [\d.]+ seconds\.\n\n/;

export function splitMinimaxPrompt(value) {
  const text = value || '';
  const trigger = /^(BUNNY)\s*\r?\n\s*/i.exec(text);
  const body = (trigger ? text.slice(trigger[0].length) : text).replace(alignmentLine, '');
  const match =
    /^integrated_multimodal_description:\s*([\s\S]*?)(?:\r?\n\s*overall_soundscape:\s*([\s\S]*?))?(?:\r?\n\s*non_diegetic_music:\s*([\s\S]*))?\s*$/.exec(
      body,
    );
  if (
    !match ||
    /(?:^|\n)\s*(?:integrated_multimodal_description|overall_soundscape|non_diegetic_music):/.test(
      (match[1] || '') + '\n' + (match[2] || '') + '\n' + (match[3] || ''),
    )
  )
    return { scene: body, sound: '', music: '', trigger: !!trigger, raw: true };
  return {
    scene: match[1] || '',
    sound: match[2] || '',
    music: match[3] || '',
    trigger: !!trigger,
    raw: false,
  };
}

export function addMinimaxFrameAlignment(prompt, mode, frames) {
  const trigger = /^(BUNNY)\s*\r?\n\s*/i.exec(prompt);
  const original = trigger ? prompt.slice(trigger[0].length) : prompt;
  const body = original.replace(alignmentLine, '');
  if (
    body === original &&
    /^(?:How the reference pictures align with the target video|For the target video)[,:]/i.test(body)
  )
    return prompt;
  const time = ((frames - 1) / 24).toFixed(2);
  const instruction =
    mode === videoFrameMode.first
      ? 'For the target video, Picture 1 is the first frame at 0.00 seconds.'
      : mode === videoFrameMode.last
        ? `For the target video, Picture 1 is the final frame at ${time} seconds.`
        : mode === videoFrameMode.firstLast
          ? `How the reference pictures align with the target video: Picture 1 is the first frame at 0.00 seconds; Picture 2 is the final frame at ${time} seconds.`
          : '';
  return `${trigger ? 'BUNNY\n\n' : ''}${instruction ? instruction + '\n\n' : ''}${body}`;
}

export function combineMinimaxPrompt({ scene = '', sound = '', music = '', trigger = false, raw = false }) {
  if (raw && !sound.trim() && !music.trim()) return `${trigger ? 'BUNNY\n\n' : ''}${scene}`;
  const values = [scene, sound, music];
  const parts = values
    .map((value, index) => (index === 0 || value.trim() ? `${labels[index]}: ${value.trim()}` : ''))
    .filter(Boolean);
  return `${trigger ? 'BUNNY\n\n' : ''}${parts.join('\n\n')}`;
}
