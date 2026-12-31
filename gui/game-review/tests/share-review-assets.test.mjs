import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync, mkdirSync, readFileSync, rmSync, statSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {shareReviewAssets} from '../scripts/share-review-assets.mjs';

test('이름과 빌드가 달라도 동일한 에셋만 공유하고 원본 삭제 후에도 유지한다', t => {
  const root = mkdtempSync(join(tmpdir(), 'share-review-'));
  t.after(() => rmSync(root, {recursive:true, force:true}));
  function build(id, values) {
    const bundle = join(root, '2026-12-18_00-00-00-' + id, 'ui-review');
    mkdirSync(join(bundle, 'assets'), {recursive:true});
    const files = Object.entries(values).map(([name, content]) => {
      const path = 'assets/' + name;
      writeFileSync(join(bundle, path), content);
      return {path, sha256:createHash('sha256').update(content).digest('hex')};
    });
    shareReviewAssets(root, bundle, files);
    writeFileSync(join(bundle, 'manifest.json'), JSON.stringify({kind:'slime-ui-review', files}));
    return bundle;
  }
  const first = build('aaaaaa', {'a.js':'one','b.js':'two'});
  const second = build('bbbbbb', {'c.js':'one','a.js':'new','d.js':'one'});
  const inode = (dir, name) => statSync(join(dir, 'assets', name)).ino;
  assert.equal(inode(first,'a.js'), inode(second,'c.js'));
  assert.equal(inode(second,'d.js'), inode(second,'c.js'));
  assert.notEqual(inode(first,'a.js'), inode(second,'a.js'));
  assert.equal(statSync(join(second,'assets/c.js')).mode & 0o777, 0o444);
  rmSync(first, {recursive:true});
  assert.equal(readFileSync(join(second,'assets/c.js'),'utf8'), 'one');
  const bad = build('cccccc', {'x.js':'ok','y.js':'link'});
  for (const name of ['x.js','y.js']) rmSync(join(bad,'assets',name));
  writeFileSync(join(bad,'assets/x.js'),'tampered',{mode:0o444});
  symlinkSync('x.js',join(bad,'assets/y.js'));
  const last = build('dddddd', {'x.js':'ok','y.js':'link'});
  assert.equal(readFileSync(join(last,'assets/x.js'),'utf8'), 'ok');
  assert.equal(readFileSync(join(last,'assets/y.js'),'utf8'), 'link');
});
