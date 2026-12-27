import * as esbuild from 'esbuild';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';

const watchOption = '--watch=forever';
const phaserPath = 'ui/map/vendor/field-renderer/phaser.mjs';
const duplicateKeyWarning = 'duplicate-object-key';

// Phaser 3.90.0의 배포본에 이미 포함된 세 RTree 키만 제외한다.
// 다른 파일과 다른 중복 키 경고는 그대로 출력한다.
const knownPhaserKeys = new Set(['compareMinX', 'compareMinY', 'toBBox']);
const knownPhaserHash = '7162b8e9cd971ce5f53b7822c55d0348385caa08380784e94851a092997ea09d';
export function isKnownPhaserWarning(warning, verifiedHash) {
  if (verifiedHash !== knownPhaserHash) return false;
  if (warning.id !== duplicateKeyWarning || warning.location?.file !== phaserPath) return false;
  const match = /^Duplicate key "([^"]+)" in object literal$/.exec(warning.text);
  return !!match && knownPhaserKeys.has(match[1]);
}

const watch = process.argv.slice(2).includes(watchOption);
if (process.argv.slice(2).some(arg => arg !== watchOption)) throw new Error('지원하지 않는 빌드 옵션입니다.');
const options = {
  entryPoints: ['app.jsx'], bundle: true, minify: true,
  loader: {'.yaml': 'text', '.md': 'text'}, legalComments: 'linked',
  define: {'process.env.NODE_ENV': '"production"'}, outfile: 'dist/app.js',
  logLevel: 'silent',
  plugins: [{name: 'report-build-diagnostics', setup(build) {
    build.onStart(() => { if (watch) console.error('[watch] build started'); });
    build.onEnd(async result => {
      let hash;
      try { hash = createHash('sha256').update(await readFile(phaserPath)).digest('hex'); } catch {}
      const warnings = result.warnings.filter(warning => !isKnownPhaserWarning(warning, hash));
      for (const [messages, kind] of [[result.errors, 'error'], [warnings, 'warning']]) {
        for (const message of await esbuild.formatMessages(messages, {kind, color: !!process.stderr.isTTY})) process.stderr.write(message);
      }
      if (watch) console.error(result.errors.length ? '[watch] build failed' : '[watch] build finished');
    });
  }}],
};
if (watch) {
  const context = await esbuild.context(options);
  await context.watch();
  for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, async () => { await context.dispose(); process.exit(0); });
} else {
  try { await esbuild.build(options); } catch { process.exitCode = 1; }
}
