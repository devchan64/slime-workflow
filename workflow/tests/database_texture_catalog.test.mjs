import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

test('DB 신규 빌보드는 정적 카탈로그 없이 선택 리소스가 된다',()=>{
 const currentSourceText=readFileSync(new URL('../../gui/ui/map/block-map-review.js',import.meta.url),'utf8');
 const currentLoopSource=currentSourceText.slice(currentSourceText.indexOf('for(const currentResourceKey of currentResourceKeys){'),currentSourceText.indexOf('const loadedTextureImages='));
 const currentDatabaseImage={url:'/management/map-assets/database-images/abc',sha256:'abc',width:128,height:96,assetType:'props'};
 const currentContextValues={currentResourceKeys:['new-cart'],currentMapRecord:{imageManifest:{'new-cart':currentDatabaseImage}},currentTextureRecords:{},currentSelectedTextureRecords:{},currentSelectedGameKeys:{}};
 vm.runInNewContext(currentLoopSource,currentContextValues);
 assert.equal(currentContextValues.currentSelectedTextureRecords['new-cart'].billboard_category,'props');
 assert.equal(currentContextValues.currentSelectedTextureRecords['new-cart'].path,currentDatabaseImage.url);
 assert.equal(currentContextValues.currentSelectedGameKeys['new-cart'],'new-cart');
 currentDatabaseImage.assetType='invalid';
 assert.throws(()=>vm.runInNewContext(currentLoopSource,currentContextValues),/분류 오류/);
});

test('지도와 초안의 원본 경로를 우선하고 관리 ID로 대체 조회한다', () => {
  const source = readFileSync(new URL('../../gui/ui/map/block-map-review.js', import.meta.url), 'utf8');
  const code = source.slice(source.indexOf('const SCENERY_ID_PREFIX'), source.indexOf('for(const currentResourceKey of currentResourceKeys)'));
  const context = vm.createContext({
    currentGameTextureSources: { tree: '/tree.png', fern: '/missing.png' },
    currentTextureRecords: {
      tree: { source: '/old.png' },
      alias: { source: '/tree.png' },
      fern: { source: '/other.png' },
      shrub: { managementId: 'image.scenery.fern' },
    },
  });
  vm.runInContext(code, context);
  assert.equal(context.findReviewTexture('tree')[0], 'alias');
  assert.equal(context.findReviewTexture('fern')[0], 'shrub');
  assert.equal(context.findReviewTexture('shrub')[0], 'shrub');
  assert.equal(context.findReviewTexture('unknown'), undefined);
});
