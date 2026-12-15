import assert from 'node:assert/strict';
import {generatorPageIdentity, generatorPages} from '../../gui/generatorPageRegistry.mjs';
assert.equal(generatorPageIdentity('kimodo').changelog, 'kimodo-generator');
assert.equal(generatorPageIdentity('wan22-vace').changelog, 'wan22-vace-generator');
assert.equal(generatorPageIdentity('dwpose').changelog, 'dwpose-generator');
for(const service of ['wan22-animate2','wan22-i2v','wan21-t2v','wan21-i2v','minimax-h3-i2v','minimax-h3-ref2va','minimax-h3-image','minimax-h3-building'])
  assert.equal(generatorPageIdentity(service).changelog,`${service}-generator`);
assert.deepEqual(generatorPageIdentity('asset-editor'),{title:'공용 빌보드 에셋 관리',changelog:'asset-editor'});
assert.equal(generatorPageIdentity('qwen-image-layered').changelog,'qwen-image-layered-generator');
assert.deepEqual(Object.keys(generatorPages).sort(),['asset-editor','qwen-image-layered','minimax-h3-character', 'minimax-h3-expression', 'minimax-h3-prop', 'minimax-h3-vegetation', 'minimax-h3-billboard', 'minimax-h3-seamless', 'minimax-h3-mannequin','dwpose','kimodo','minimax-h3-building','minimax-h3-i2v','minimax-h3-image','minimax-h3-ref2va','wan21-i2v','wan21-t2v','wan22-animate2','wan22-fun-control','wan22-i2v','wan22-vace'].sort());
for(const value of ['__proto__','toString','missing','']) assert.throws(()=>generatorPageIdentity(value));
