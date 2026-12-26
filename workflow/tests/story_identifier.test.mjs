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

function loadStoryComponent(entry='ui/story/EpisodeReview.jsx') {
  const bundle = buildSync({
    absWorkingDir: fileURLToPath(gui),
    entryPoints: [entry],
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
  const html = renderToStaticMarkup(React.createElement(loadStoryComponent(), {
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

test('등록 삽화 후보가 없으면 저장 버튼 옆에 선택 방법을 표시한다',()=>{
  const scene='CS-GARAM-SC0015',asset='cs-garam-ep07-art-003-main';
  const row={scene,screen:'step-08',route:'DSL-01',asset,actor:'가람',text:'대사'};
  const html=renderToStaticMarkup(React.createElement(loadStoryComponent(),{
    episode:'CS-GARAM-EP07',position:{selected:scene+'/step-08',panel:'picture'},search:'',
    data:{rows:[row],scenes:{[scene]:scene},assets:{[asset]:{uses:[]}}},
  }));
  assert.match(html,/등록 삽화를 검색하고 교체 후보를 선택하세요.*<button disabled="">교체안 저장/);
});

test('타임라인 변경이 남으면 원장 동기화와 구간 이동을 잠그고 해결 방법을 알린다',()=>{
  const panel=loadStoryComponent('StoryDraftPanel.jsx');
  const timeline=loadStoryComponent('StoryTimeline.jsx');
  const workspace={revisions:[],savedSceneSource:'draft',changed:true};
  const result={steps:[{id:'a',op:'wait',durationMs:500},{id:'b',op:'wait',durationMs:750}]};
  for(const dirty of [true,false]){
    const draft=renderToStaticMarkup(React.createElement(panel,{workspace,source:'draft',timelineDirty:dirty}));
    assert.equal(draft.includes('타임라인 변경을 적용하거나 수정 취소하세요.'),dirty);
    assert.equal((draft.match(/<button disabled/g)??[]).length,dirty?3:0);
    const html=renderToStaticMarkup(React.createElement(timeline,{result,dirty}));
    assert.equal(html.includes('<button type="button" disabled="">다음 구간'),dirty);
    assert.equal(html.includes('다른 구간으로 이동하려면'),dirty);
  }
});
