export const storyScope = Object.freeze({
  opening: 'opening',
  episode: 'episode',
  all: 'all',
  special: 'special',
});

export const storyMode = Object.freeze({
  review: 'review',
  edit: 'edit',
  play: 'play',
});

export const storyErrorArea = Object.freeze({
  load: 'load',
  save: 'save',
  preview: 'preview',
  facts: 'facts',
});

export const storyWorkspaceAction = Object.freeze({
  import: 'import',
  export: 'export',
  open: 'open',
  save: 'save',
});

export const storyWorkspaceKind = Object.freeze({
  registered: 'registered',
  rehearsal: 'rehearsal',
  preview: 'preview',
});

export const storySyncStatus = Object.freeze({
  draft: 'draft',
  unchanged: 'unchanged',
});

export const storyStatus = Object.freeze({
  COMPLETED: 'COMPLETED',
  WAIT_CHOICE: 'WAIT_CHOICE',
  WAIT_INPUT: 'WAIT_INPUT',
  WAIT_BATTLE: 'WAIT_BATTLE',
  WAIT_EVENT: 'WAIT_EVENT',
  WAIT_ANIMATION: 'WAIT_ANIMATION',
});

export const storyInput = Object.freeze({
  choice: 'choice',
  continue: 'continue',
  battle: 'battle',
  approved: 'approved',
  child: 'child',
  shown: 'shown',
  skip: 'skip',
});

export const storyBattleResult = Object.freeze({
  victory: 'victory',
  defeat: 'defeat',
  escape: 'escape',
});

export const storyTrigger = Object.freeze({
  enter: 'enter',
  exit: 'exit',
});

export const storyOp = Object.freeze({
  choice: 'choice',
  branch: 'branch',
  camera: 'camera',
  disappear: 'disappear',
  moveVisual: 'moveVisual',
  face: 'face',
  emote: 'emote',
  wait: 'wait',
  fade: 'fade',
  parallel: 'parallel',
  appear: 'appear',
  battle: 'battle',
  sound: 'sound',
  music: 'music',
  motion: 'motion',
  interact: 'interact',
  moveActor: 'moveActor',
  complete: 'complete',
  arrive: 'arrive',
  say: 'say',
  show: 'show',
});

export const storyMapKind = Object.freeze({
  town: 'town',
});

export const storyBinding = Object.freeze({
  stages: 'stages',
  regions: 'regions',
  positions: 'positions',
  formations: 'formations',
  position: 'position',
  encounterPosition: 'encounterPosition',
  returnPosition: 'returnPosition',
  anchor: 'anchor',
  direction: 'direction',
  attackMotion: 'attackMotion',
});

export const storyStageGroup = Object.freeze({
  anchors: 'anchors',
  paths: 'paths',
  actors: 'actors',
});

export const storyFacing = Object.freeze({
  left: 'left',
  right: 'right',
});

export const storyAttack = Object.freeze({
  melee: 'melee',
  ranged: 'ranged',
});

export const storyMusicAction = Object.freeze({
  play: 'play',
  stop: 'stop',
});

export const storyPlayerMode = Object.freeze({
  auto: 'auto',
});

export const storyField = Object.freeze({
  id: 'id',
  op: 'op',
  at: 'at',
  next: 'next',
  options: 'options',
  cases: 'cases',
  portrait: 'portrait',
  asset: 'asset',
  actor: 'actor',
  durationMs: 'durationMs',
  text: 'text',
  action: 'action',
  focus: 'focus',
  anchor: 'anchor',
  path: 'path',
  clip: 'clip',
  direction: 'direction',
  expression: 'expression',
  zoom: 'zoom',
});

export const storyEpisode = Object.freeze({
  prologue: 'CS-GARAM-EP00',
  defaultEpisode: 'CS-GARAM-EP01',
});

export const storyReviewPanel = Object.freeze({
  review: 'review',
  picture: 'picture',
});
