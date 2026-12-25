import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';

const bundles = [
  {directory: './ui/map/vendor/field-renderer/', files: [
    'field-renderer.mjs', 'town-renderer.mjs', 'game-render-profile.mjs', 'phaser.mjs', 'LICENSE.phaser.md',
  ]},
  {directory: './ui/battle/vendor/battle-renderer/', files: ['battle-renderer.mjs']},
];
const manifestName = 'manifest.yaml';
const enginePattern = /^engine_version: '([0-9]+\.[0-9]+\.[0-9]+)'$/gm;
const versionPattern = /^version: '([0-9]+\.[0-9]+\.[0-9]+)'$/gm;
const hashPattern = /^  ([\w.-]+): ([a-f0-9]{64})$/gm;

function readVersion(manifest, pattern) {
  const matches = [...manifest.matchAll(pattern)];
  if (matches.length !== 1) throw Error('배포 버전을 확인할 수 없습니다.');
  return matches[0][1];
}

/** GUI는 게임 소스에 접근하지 않고 채택한 두 매니페스트와 모든 파일을 검증한다. */
async function verifyBundle({directory, files}) {
  const root = new URL(directory, import.meta.url);
  const manifest = await readFile(new URL(manifestName, root), 'utf8');
  const engine = readVersion(manifest, enginePattern);
  const version = readVersion(manifest, versionPattern);
  const [major, minor] = engine.split('.').map(Number);
  if ((major > 1 || (major === 1 && minor >= 1)) && engine !== version) {
    throw Error(`엔진과 렌더러 버전이 다릅니다. ${engine} / ${version}`);
  }
  const hashes = [...manifest.matchAll(hashPattern)];
  if (hashes.length !== files.length) throw Error(`배포 파일 수 불일치 ${directory}`);
  for (const file of files) {
    const expected = hashes.find(match => match[1] === file)?.[2];
    const actual = createHash('sha256').update(await readFile(new URL(file, root))).digest('hex');
    if (actual !== expected) throw Error(`배포본 해시가 다릅니다. ${file}`);
  }
  return engine;
}

try {
  const versions = await Promise.all(bundles.map(verifyBundle));
  if (new Set(versions).size !== 1) throw Error('두 렌더러의 엔진 버전이 다릅니다.');
} catch (error) {
  console.error('필드·전투 배포본을 확인하세요. ./scripts/workflow.sh setup --scope renderer', error.message);
  process.exitCode = 1;
}
