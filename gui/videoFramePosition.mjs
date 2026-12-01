export function videoFramePosition(time,frames,fps) {
  if(!Number.isFinite(time) || time<0 || !Number.isSafeInteger(frames) || frames<=0 || frames>1000000 || !Number.isFinite(fps) || fps<=0 || fps>240)return null;
  return Math.min(frames-1,Math.floor(time*fps+1e-7));
}
