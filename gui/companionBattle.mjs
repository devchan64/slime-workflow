import { battleActorId, COMPANION_PREFIX } from './battlePreviewIds.mjs';
import { sheetSourceId, spriteAction } from './spriteSheetIds.mjs';
import { managementCommandIds } from './managementIds.mjs';

export const isCompanion = (id) => id.startsWith(COMPANION_PREFIX);
export const isHumanActor = (id) => id === battleActorId.player || isCompanion(id);

export function companionCatalog(items) {
  const catalog = new Map();
  for (const profile of items) {
    const key = COMPANION_PREFIX + profile.id;
    if (catalog.has(key) || !profile.idle || !profile.attack)
      throw Error('동료 등록 정보를 확인하세요. ' + profile.id);
    catalog.set(key, profile);
  }
  return catalog;
}

export async function loadCompanionBattleActor(profile, role, command, resolveHeight) {
  async function read(action) {
    const { path, animationId, version, clipId } = profile[action];
    const sheet = await command(managementCommandIds.sheetImage, { source: sheetSourceId.assets, path });
    const { animation, runtimeDimensions } = sheet;
    if (
      animation.animationId !== animationId ||
      animation.version !== version ||
      !animation.clips.some((clip) => clip.clipId === clipId && clip.action === action)
    )
      throw Error(profile.name + '의 등록 정보와 시트가 다릅니다. ' + action);
    return {
      ...sheet,
      path,
      clipId,
      runtimeDimensions: {
        ...runtimeDimensions,
        referenceBodyHeight: resolveHeight(runtimeDimensions, animation),
      },
    };
  }
  const [idle, attack] = await Promise.all([read(spriteAction.idle), role === spriteAction.attack ? read(spriteAction.attack) : null]);
  return {
    id: COMPANION_PREFIX + profile.id,
    name: profile.name,
    direction: profile.direction,
    idle,
    attack,
    hurt: null,
    fallbackIdle: idle,
  };
}
