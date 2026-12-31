import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync, mkdirSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {findMatchingReviewBundle} from '../scripts/reuse-review-bundle.mjs';

test('동일 출처와 파일을 가진 검수 번들만 재사용한다', currentTestContext => {
  const currentTemporaryRoot = mkdtempSync(join(tmpdir(), 'review-bundle-'));
  currentTestContext.after(() => rmSync(currentTemporaryRoot, {recursive:true, force:true}));
  const currentBundlePath = join(currentTemporaryRoot, '2026-12-18_00-00-00-abcdef', 'ui-review');
  mkdirSync(join(currentBundlePath, 'assets'), {recursive:true});
  const currentAssetPath = join(currentBundlePath, 'assets/sample.js');
  const currentManifestData = {
    createdAt:'2026-12-18T00:00:00Z', sourceCommit:'a'.repeat(40),
    files:[{path:'assets/sample.js', sha256:createHash('sha256').update('sample').digest('hex')}],
  };
  writeFileSync(currentAssetPath, 'sample');
  writeFileSync(join(currentBundlePath, 'manifest.json'), JSON.stringify(currentManifestData));
  assert.equal(findMatchingReviewBundle(currentTemporaryRoot, {...currentManifestData, createdAt:'2026-12-18T01:00:00Z'}), currentBundlePath);
  assert.equal(findMatchingReviewBundle(currentTemporaryRoot, {...currentManifestData, sourceCommit:'b'.repeat(40)}), undefined);
  writeFileSync(currentAssetPath, 'broken');
  assert.equal(findMatchingReviewBundle(currentTemporaryRoot, currentManifestData), undefined);
});
