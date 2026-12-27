import {chatPanel, chatQuery} from './projectChatNavigation.mjs';
import {managementServiceIds} from './managementIds.mjs';

export const gpuActivity = Object.freeze({idle:'idle', busy:'busy', unavailable:'unavailable'});
export const gpuMemory = Object.freeze({vram:'vram', gtt:'gtt'});

export function isGpuActivity(value) {
  return Object.values(gpuActivity).includes(value);
}

export function validGpuProcesses(status, processes) {
  if (processes == null) return true;
  if (!Array.isArray(processes)) return false;
  if (status === gpuActivity.idle && processes.length > 0) return false;
  if (status === gpuActivity.busy && processes.length === 0) return false;
  return processes.every(process => {
    if (!process || typeof process !== 'object' || Array.isArray(process)) return false;
    const labels = [process.command, process.id];
    if (labels.some(value => value != null && typeof value !== 'string')) return false;
    return [process.pid, process.gpu_parent_pid].every(value =>
      value == null || typeof value === 'number' || typeof value === 'string');
  });
}

const jobPages = new Map([
  [managementServiceIds.kimodo, '/management/frame/kimodo-generator/'],
  [managementServiceIds.hermesAgent, '/management/frame/hermes-agent/'],
]);
const legacyCommands = new Map([
  ['Kimodo 모션·SOMA 렌더', managementServiceIds.kimodo],
  ['헤르메스 작업', managementServiceIds.hermesAgent],
]);

// 서비스 ID를 보내지 않는 이전 게이트웨이에만 명령 표시명 호환표를 적용한다.
export function processJobLink(process, search) {
  const service = process.service === undefined ? legacyCommands.get(process.command) : process.service;
  const page = jobPages.get(service);
  if (!page || !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(process.id || '')) return null;
  const parameters = new URLSearchParams({[chatQuery.job]:process.id});
  if (service === managementServiceIds.hermesAgent) parameters.set(chatQuery.panel, chatPanel.jobs);
  const session = new URLSearchParams(search).get(chatQuery.session);
  if (session && /^[a-f0-9]{32}$/.test(session)) parameters.set(chatQuery.session, session);
  return page + '?' + parameters;
}
