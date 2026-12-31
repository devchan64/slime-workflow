import test from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';

test('전장 재생성 시 이미지 로더만 브라우저 방식으로 바꾸고 공용 설정을 보존한다', async () => {
 const {outputFiles} = await build({
  entryPoints: ['review/battlefield-game.ts'], bundle: true, write: false, format: 'esm',
  plugins: [{
   name: 'capture-game-config',
   setup(builder) {
    builder.onResolve({filter: /^phaser$/}, () => ({path: 'phaser', namespace: 'stub'}));
    builder.onLoad({filter: /.*/, namespace: 'stub'}, () => ({
     contents: 'export default {Game: class {constructor(config) {this.config = config}}}',
    }));
   },
  }],
 });
 const {BattlefieldReviewGame} = await import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}`);
 const config = Object.freeze({width: 960, loader: Object.freeze({maxParallelDownloads: 8})});
 const game = new BattlefieldReviewGame(config);
 assert.deepEqual(game.config, {width: 960, loader: {maxParallelDownloads: 8, imageLoadType: 'HTMLImageElement'}});
 assert.equal(new BattlefieldReviewGame().config.loader.imageLoadType, 'HTMLImageElement');
});
