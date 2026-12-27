import { generationQuery, generationView } from './generationProposalIds.mjs';
import { managementServiceIds as service } from './managementIds.mjs';
import {
  AUDIO_HISTORY, DWPOSE_HISTORY, KIMODO_HISTORY, MINI_MAX_IMAGE_HISTORY,
  MINI_MAX_VIDEO_HISTORY, TRANSLATION_HISTORY,
} from './generationHistoryRoutes.mjs';

const imageTool = /^minimax-h3-(character|expression|prop|vegetation|billboard|seamless|building|mannequin|image)-generator$/;
const GENERAL_IMAGE = 'image';
const historyRoutes = new Map([
  ['minimax-h3-i2v-generator', [MINI_MAX_VIDEO_HISTORY, service.minimaxH3I2v]],
  ['minimax-h3-ref2va-generator', [MINI_MAX_VIDEO_HISTORY, service.minimaxH3Ref2va]],
  [service.sfxDashengAudiogen, [AUDIO_HISTORY, service.sfxDashengAudiogen]],
  [service.musicHeartmula, [AUDIO_HISTORY, service.musicHeartmula]],
  [service.musicMinimax, [AUDIO_HISTORY, service.musicMinimax]],
  ['kimodo-generator', [KIMODO_HISTORY]],
  ['dwpose-generator', [DWPOSE_HISTORY]],
  [service.promptTranslation, [TRANSLATION_HISTORY]],
]);

// 일반 이미지 생성기는 form 없이 열고, 이력을 지원하지 않는 도구에는 링크를 만들지 않는다.
export function toolHistoryLink(id, session = '') {
  const image = imageTool.exec(id);
  const route = image ? [MINI_MAX_IMAGE_HISTORY] : historyRoutes.get(id);
  if (!route) return '';
  const [path, serviceId] = route;
  const params = new URLSearchParams();
  if (image && image[1] !== GENERAL_IMAGE) params.set(generationQuery.form, image[1]);
  if (serviceId) params.set(generationQuery.service, serviceId);
  if (id === service.promptTranslation) params.set(generationQuery.view, generationView.history);
  if (session) params.set(generationQuery.session, session);
  return path + (params.size ? '?' + params : '');
}
