import assert from 'node:assert/strict';
import {generatorPageIdentity, generatorPages} from '../../gui/generatorPageRegistry.mjs';
assert.equal(generatorPageIdentity('animationgpt').changelog, 'animationgpt-generator');
assert.equal(generatorPageIdentity('kimodo').changelog, 'kimodo-generator');
assert.equal(generatorPageIdentity('dwpose').changelog, 'dwpose-generator');
for(const service of ['minimax-h3-i2v','minimax-h3-ref2va','minimax-h3-image','minimax-h3-building'])
  assert.equal(generatorPageIdentity(service).changelog,`${service}-generator`);
assert.deepEqual(generatorPageIdentity('asset-editor'),{title:'빌보드 에셋 관리',changelog:'asset-editor'});
for(const service of ['qwen-image-layered','see-through']) assert.throws(()=>generatorPageIdentity(service));
assert.deepEqual(Object.keys(generatorPages).sort(),['modeling-studio','animationgpt','music-minimax','asset-editor','minimax-h3-character', 'minimax-h3-expression', 'minimax-h3-prop', 'minimax-h3-vegetation', 'minimax-h3-billboard', 'minimax-h3-seamless', 'minimax-h3-mannequin','dwpose','kimodo','minimax-h3-building','minimax-h3-i2v','minimax-h3-image','minimax-h3-ref2va'].sort());
for(const value of ['__proto__','toString','missing','']) assert.throws(()=>generatorPageIdentity(value));
