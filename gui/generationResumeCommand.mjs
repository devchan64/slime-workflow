// The gateway exposes reviewed resume for these services; audio and translation
// validate the same fingerprint on their regular resume command.
const reviewedServices = new Set([
  "minimax-h3-image", "minimax-h3-i2v", "minimax-h3-ref2va", "kimodo", "dwpose", "qwen-image-layered", "see-through",
]);
const fingerprintResumeServices = new Set(["music-heartmula", "sfx-dasheng-audiogen", "prompt-translation"]);

export function generationResumeCommand(service) {
  if (reviewedServices.has(service)) return "resume-reviewed";
  if (fingerprintResumeServices.has(service)) return "resume";
  return null;
}
