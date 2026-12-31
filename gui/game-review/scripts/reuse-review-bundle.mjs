// 새 빌드와 출처 및 내용이 일치하는 최근 완성본만 재사용한다.
import {createHash} from 'node:crypto';
import {lstatSync, readFileSync, readdirSync} from 'node:fs';
import {join} from 'node:path';
import {isDeepStrictEqual} from 'node:util';

export function findMatchingReviewBundle(reviewTemporaryRoot, currentReviewManifest) {
  const recentReviewNames = readdirSync(reviewTemporaryRoot, {withFileTypes:true})
    .filter(currentReviewEntry => currentReviewEntry.isDirectory() && /^\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-zA-Z0-9]{6}$/.test(currentReviewEntry.name))
    .map(currentReviewEntry => currentReviewEntry.name).sort().reverse().slice(0, 4);
  for (const currentReviewName of recentReviewNames) {
    const candidateBundlePath = join(reviewTemporaryRoot, currentReviewName, 'ui-review');
    const candidateManifestPath = join(candidateBundlePath, 'manifest.json');
    try {
      if (!lstatSync(candidateBundlePath).isDirectory() || !lstatSync(candidateManifestPath).isFile()) continue;
      const candidateReviewManifest = JSON.parse(readFileSync(candidateManifestPath, 'utf8'));
      if (!Number.isFinite(Date.parse(candidateReviewManifest.createdAt)) ||
          !isDeepStrictEqual({...candidateReviewManifest, createdAt:currentReviewManifest.createdAt}, currentReviewManifest)) continue;
      if (readdirSync(candidateBundlePath, {recursive:true, withFileTypes:true})
          .some(currentBundleEntry => !currentBundleEntry.isDirectory() && !currentBundleEntry.isFile())) continue;
      if (currentReviewManifest.files.every(currentReviewFile =>
        createHash('sha256').update(readFileSync(join(candidateBundlePath, currentReviewFile.path))).digest('hex') === currentReviewFile.sha256)) {
        return candidateBundlePath;
      }
    } catch (currentReadError) {
      if (!(currentReadError instanceof SyntaxError || currentReadError.code)) throw currentReadError;
    }
  }
}
