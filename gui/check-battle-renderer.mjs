import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';

/** 설치된 배포본이 채택된 manifest와 일치하는지 빌드 전에 검사한다. */
async function verifyPinnedFile(currentManifestPath,currentFilePath,currentFileName){
  const currentManifest=await readFile(new URL(currentManifestPath,import.meta.url),'utf8');
  const currentMatches=[...currentManifest.matchAll(new RegExp(`^  ${currentFileName.replaceAll('.','\\.')}:\\s*([a-f0-9]{64})$`,'gm'))];
  if(currentMatches.length!==1)throw Error(`고정된 해시가 없습니다: ${currentFileName}`);
  const currentActualHash=createHash('sha256').update(await readFile(new URL(currentFilePath,import.meta.url))).digest('hex');
  if(currentActualHash!==currentMatches[0][1])throw Error(`배포본 해시가 다릅니다: ${currentFileName}`);
}
try{
  await verifyPinnedFile('./ui/battle/vendor/battle-renderer/manifest.yaml','./ui/battle/vendor/battle-renderer/battle-renderer.mjs','battle-renderer.mjs');
  await verifyPinnedFile('./ui/map/vendor/field-renderer/manifest.yaml','./ui/map/vendor/field-renderer/phaser.mjs','phaser.mjs');
}catch(currentError){
  console.error('전투 렌더러 또는 Phaser 배포본을 확인할 수 없습니다. slime-workflow 루트에서 ./scripts/workflow.sh setup --scope renderer 를 실행하세요.',currentError.message);
  process.exitCode=1;
}
