// 빌드 잠금 안에서 미게시 출력만 바꾼다. 별도 객체 저장소 없이 남아 있는 번들이 파일을 소유한다.
import {createHash} from 'node:crypto';
import {chmodSync, linkSync, lstatSync, readFileSync, readdirSync, realpathSync, renameSync, unlinkSync} from 'node:fs';
import {join, resolve} from 'node:path';
import { UI_REVIEW_MANIFEST_KIND } from './review-manifest-kind.mjs';


function assetPath(bundle, name) {
  if (typeof name !== 'string' || !name.startsWith('assets/') ||
      name.split('/').some(part => !part || part.startsWith('.'))) return;
  const file = resolve(bundle, name);
  if (realpathSync(file) !== file || !lstatSync(file).isFile()) return;
  return file;
}

function replaceWithLink(source, target) {
  const temporary = target + '.share';
  try {
    linkSync(source, temporary);
  } catch (error) {
    if (['EXDEV','EMLINK','EPERM','EOPNOTSUPP','ENOENT'].includes(error.code)) return false;
    throw error;
  }
  try {
    renameSync(temporary, target);
  } finally {
    try { unlinkSync(temporary); } catch (error) { if (error.code !== 'ENOENT') throw error; }
  }
  return true;
}

export function shareReviewAssets(root, output, files) {
  const pending = new Map();
  let shared = 0;
  for (const {path, sha256} of files) {
    if (!path.startsWith('assets/')) continue;
    const target = assetPath(output, path);
    if (!target || lstatSync(target).nlink !== 1) throw new Error('검수 출력 경로 오류');
    chmodSync(target, 0o444);
    const previous = pending.get(sha256);
    if (previous && replaceWithLink(previous[0], target)) shared++;
    if (previous) previous.push(target);
    else pending.set(sha256, [target]);
  }

  // 최신 번들부터 찾되 중간에 빠졌다가 다시 등장한 에셋도 재사용한다.
  for (const run of readdirSync(root).sort().reverse()) {
    if (!pending.size) break;
    if (!/^\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-zA-Z0-9]{6}$/.test(run)) continue;
    const bundle = join(root, run, 'ui-review');
    if (bundle === output) continue;
    let manifest;
    try {
      const file = join(bundle, 'manifest.json');
      if (realpathSync(file) !== file || !lstatSync(file).isFile()) continue;
      manifest = JSON.parse(readFileSync(file, 'utf8'));
    } catch (error) {
      if (error instanceof SyntaxError || error.code) continue;
      throw error;
    }
    if (manifest?.kind !== UI_REVIEW_MANIFEST_KIND || !Array.isArray(manifest.files)) continue;
    for (const record of manifest.files) {
      const targets = pending.get(record?.sha256);
      if (!targets) continue;
      let source;
      try {
        source = assetPath(bundle, record.path);
        if (!source || (lstatSync(source).mode & 0o7777) !== 0o444 ||
            createHash('sha256').update(readFileSync(source)).digest('hex') !== record.sha256) continue;
      } catch (error) {
        if (error.code) continue;
        throw error;
      }
      for (const target of targets) {
        if (replaceWithLink(source, target) && target === targets[0]) shared++;
      }
      pending.delete(record.sha256);
    }
  }
  return shared;
}
