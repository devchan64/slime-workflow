import test from 'node:test';
import assert from 'node:assert/strict';
import linkHermesImages from '../../gui/linkHermesImages.mjs';

const path = '/management/assistant/hermes-image/2026-12-15_20-39-18-b7109b9d';
const text = value => ({type:'text', value});
const element = (tagName, children) => ({type:'element', tagName, children});

test('일반 텍스트의 이미지 경로를 링크로 변환하고 주변 문장을 보존한다', () => {
  const node = element('p', [text(`결과 이미지: ${path} 완료`)]);
  linkHermesImages()(node);
  assert.equal(node.children[0].value, '결과 이미지: ');
  assert.equal(node.children[1].properties.href, path);
  assert.equal(node.children[2].value, ' 완료');
});

test('코드, 기존 링크 및 다른 주소에 포함된 경로는 변환하지 않는다', () => {
  const code = element('code', [text(path)]);
  const link = element('a', [text(path)]);
  const node = element('p', [code, link, text(`https://example.com${path} ${path}/other ${path}0`)]);
  linkHermesImages()(node);
  assert.equal(code.children[0].type, 'text');
  assert.equal(link.children[0].type, 'text');
  assert.equal(node.children.length, 3);
});
