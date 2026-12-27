import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveLookupPage, toolsWithCombatReview} from '../../gui/managementLookupPages.mjs';
import {matchesToolField} from '../../gui/toolFields.mjs';

test('조회 주소는 명시한 페이지를 우선하고 이전 명령 검색 주소를 지원한다', () => {
  assert.equal(resolveLookupPage('?panel=capabilities').id, 'capabilities');
  assert.equal(resolveLookupPage('?page=content&panel=capabilities').id, 'content');
  assert.equal(resolveLookupPage('?page=unknown&panel=capabilities'), undefined);
  assert.equal(resolveLookupPage('?panel=tools'), undefined);
});

test('전투 진단은 중복 추가하지 않고 카탈로그 원본과 기존 분야 책갈피를 보존한다', () => {
  const service = {id:'services', category:'system-management', label:'서비스'};
  const tools = [service];
  const result = toolsWithCombatReview(tools);
  assert.equal(result.length, 3);
  assert.equal(tools.length, 1);
  const combat = result.find(tool => tool.id === 'combat');
  assert.equal(combat.review_path, '/management/frame/hermes-agent/?page=combat');
  const custom = {...combat, label:'서버 진단'};
  assert.deepEqual(toolsWithCombatReview([custom]).find(t => t.id === 'combat'), custom);
  const report = resolveLookupPage('?page=reports&report=demo-r1');
  assert.equal(report.id, 'reports');
  assert.equal(toolsWithCombatReview(result).filter(t => t.id === report.id).length, 1);
  for (const field of ['all','system','system-management']) assert.ok(matchesToolField(service, field));
  assert.equal(matchesToolField(service, 'maps'), false);
});
