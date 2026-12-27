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
  complete: 'complete',
  arrive: 'arrive',
  say: 'say',
  show: 'show',
});

export const storyMapKind = Object.freeze({
  town: 'town',
});
