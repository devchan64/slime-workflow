import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {runInNewContext} from 'node:vm';

const gui = new URL('../../gui/', import.meta.url);
const require = createRequire(new URL('package.json', gui));
const React = require('react');
const {renderToStaticMarkup} = require('react-dom/server');
const {buildSync} = require('esbuild');

function loadEpisodeReview() {
  const bundle = buildSync({
    absWorkingDir: fileURLToPath(gui),
    entryPoints: ['ui/story/EpisodeReview.jsx'],
    bundle: true, platform: 'node', external: ['react'], write: false,
  });
  const module = {exports: {}};
  runInNewContext(bundle.outputFiles[0].text, {module, require, localStorage: {getItem: () => null}});
  return module.exports.default;
}

test('장면·단계·삽화는 실제 복사값과 아이콘을 한 버튼에 두고 표시 순서를 분리한다', () => {
  const scene = 'CS-GARAM-SC0015';
  const title = scene + ' 검수 장면';
  const asset = 'cs-garam-ep07-art-003-main';
  const rows = ['step-08.6', 'step-08'].map(screen => ({
    scene, screen, asset, route: 'DSL-01', actor: '가람', text: '대사',
  }));
  const html = renderToStaticMarkup(React.createElement(loadEpisodeReview(), {
    episode: 'CS-GARAM-EP07', position: {}, search: '',
    data: {rows, scenes: {[scene]: title}, assets: {[asset]: {uses: rows.map(row => scene + "/" + row.screen)}}},
  }));
  assert.doesNotMatch(html, /<summary>전체 사용처/);
  assert.ok(html.includes('<strong>전체 사용처 2곳</strong><div>' + scene + '/step-08.6 · ' + scene + '/step-08</div>'));
  const buttons = html.match(/<button [^>]*identifier-copy-button[^>]*>.*?<\/button>/gs);
  assert.equal(buttons.length, 4);
  for (const [label, value] of [['장면 ID와 제목', title], ['단계 ID', 'step-08.6'], ['단계 ID', 'step-08'], ['삽화 ID', asset]]) {
    const button = buttons.find(item => item.includes('aria-label="' + label + ' 복사 · ' + value + '"'));
    assert.ok(button, value);
    assert.ok(button.includes('<code>' + value + '</code>'));
    assert.match(button, /<svg aria-hidden="true"/);
  }
  assert.match(html, /표시 순서 step-08\.7/);
});
