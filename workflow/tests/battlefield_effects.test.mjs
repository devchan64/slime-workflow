import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=new URL('../../gui/',import.meta.url);
const require=createRequire(new URL('package.json',root));
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {outputFiles} = await require('esbuild').build({
  absWorkingDir:fileURLToPath(root), platform:'node', format:'cjs', external:['react'],
  bundle:true, write:false, entryPoints:['BattleEffects.jsx'],
});
const entry = {exports:{}};
new Function('module','exports','require',outputFiles[0].text)(entry,entry.exports,require);

test('채택된 전투 이펙트만 표시하고 광역 중심 선택과 재생 조절을 유지한다',()=>{
  const settings={mode:'area',actor:'player',min:1,max:10,layout:'spread',size:'large',
    placing:'',range:true,rings:true,marker:true,glow:true,speed:1};
  const preview={settings,choices:[{id:'player',name:'플레이어'}],current:true,message:''};
  const html=renderToStaticMarkup(React.createElement(entry.exports.default,{preview,ready:true}));
  assert.doesNotMatch(html,/기존|r3|이펙트 비교|통합 시안|disabled/);
  assert.match(html,/보라색 범위에서 피해 중심을 선택하세요/);
  assert.match(html,/이펙트 재생 속도/);
  assert.equal(html.match(/type="checkbox"/g)?.length,4);
});
