import {fileURLToPath} from 'node:url';
import {shareReviewAssets} from './share-review-assets.mjs';
import {findMatchingReviewBundle} from './reuse-review-bundle.mjs';
import {createBattlefieldPreviewPlugin} from './battlefield-preview-data.mjs';
import {createAssetListPlugin} from './asset-list-module.mjs';
import {build as buildReviewBundle} from 'vite';
import {rmdirSync, rmSync, readFileSync, writeFileSync, mkdirSync, mkdtempSync, readdirSync} from 'node:fs';
import {resolve as resolveReviewPath, relative as relativeReviewPath} from 'node:path';
import {createHash as createReviewHash} from 'node:crypto';
import {parseDocument as parseYamlDocument} from 'yaml';
import { UI_REVIEW_MANIFEST_KIND } from './review-manifest-kind.mjs';
const DIRTY_SOURCE_FLAG = 'true';


const storyDirectorSource=resolveReviewPath('src/game/storyDirector.mjs');
const storyDirectorOutput='assets/story-director.js';
const storyActorSource=resolveReviewPath('src/game/story-actors.ts');
const battlefieldEntrySource=fileURLToPath(new URL('../review/battlefield-native.ts',import.meta.url));
const reviewCatalogSource=new URL('../review/catalog.yaml',import.meta.url);
const reviewStartedTime=new Date().toISOString();
const reviewTimeParts=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(new Date()).replace(' ','_').replaceAll(':','-');
mkdirSync(resolveReviewPath('.tmp'),{recursive:true});
const reviewOutputRoot=resolveReviewPath(mkdtempSync(resolveReviewPath('.tmp',reviewTimeParts+'-')),'ui-review');
const reviewCatalogDocument=parseYamlDocument(readFileSync(reviewCatalogSource,'utf8'),{uniqueKeys:true});
if(reviewCatalogDocument.errors.length)throw new Error(reviewCatalogDocument.errors.map(currentYamlError=>currentYamlError.message).join('\n'));
const reviewCatalogValue=reviewCatalogDocument.toJS();
const reviewPageFields=['id','label','path'];
if(!reviewCatalogValue||Object.keys(reviewCatalogValue).sort().join()!=='pages,schemaVersion'||reviewCatalogValue.schemaVersion!==1||!Array.isArray(reviewCatalogValue.pages)||!reviewCatalogValue.pages.length)throw new Error('검수 카탈로그 형식 오류');
const reviewUniqueIdentifiers=new Set();
for(const currentReviewPage of reviewCatalogValue.pages){
 if(Object.keys(currentReviewPage).sort().join()!==reviewPageFields.sort().join()||reviewPageFields.some(currentFieldName=>typeof currentReviewPage[currentFieldName]!=='string'||!currentReviewPage[currentFieldName].trim())||!/^[a-z][a-z0-9-]+$/.test(currentReviewPage.id)||reviewUniqueIdentifiers.has(currentReviewPage.id)||!/^review\/[a-z-]+\.html(?:\?[a-zA-Z0-9_=&%-]+)?$/.test(currentReviewPage.path))throw new Error('검수 항목 형식 또는 ID 오류');
 reviewUniqueIdentifiers.add(currentReviewPage.id);
}
mkdirSync(reviewOutputRoot,{recursive:true});
console.log(`${reviewStartedTime}/ui-review/build ${reviewOutputRoot}`);
const currentReviewBuild=await buildReviewBundle({configFile:false,plugins:[createBattlefieldPreviewPlugin(),createAssetListPlugin()],base:'./',publicDir:false,esbuild:{jsx:'automatic',jsxImportSource:'preact'},build:{outDir:reviewOutputRoot,emptyOutDir:false,rollupOptions:{preserveEntrySignatures:'strict',input:[battlefieldEntrySource,storyActorSource,storyDirectorSource],
 output:{entryFileNames:entry=>entry.facadeModuleId===storyDirectorSource ? storyDirectorOutput : 'assets/[name]-[hash].js'}}}});
function collectReviewFiles(currentDirectoryPath){
 return readdirSync(currentDirectoryPath,{withFileTypes:true}).flatMap(currentDirectoryEntry=>{
 const currentAbsolutePath=resolveReviewPath(currentDirectoryPath,currentDirectoryEntry.name);
 return currentDirectoryEntry.isDirectory()?collectReviewFiles(currentAbsolutePath):[{path:relativeReviewPath(reviewOutputRoot,currentAbsolutePath),sha256:createReviewHash('sha256').update(readFileSync(currentAbsolutePath)).digest('hex')}];
 });
}
const reviewSourceCommit=process.env.UI_REVIEW_SOURCE_COMMIT;
if(!/^[a-f0-9]{40}$/.test(reviewSourceCommit??''))throw new Error('검수 빌드 Git 커밋을 확인할 수 없습니다.');
const currentBattleEntry=currentReviewBuild.output.find(currentOutputChunk=>currentOutputChunk.type==='chunk'&&currentOutputChunk.facadeModuleId===battlefieldEntrySource);
if(!currentBattleEntry)throw new Error('전투필드 직접 마운트 모듈이 없습니다.');
// 리허설 로더의 고정 주소를 유지하면서 클라이언트 계약도 함께 번들링한다.
if(!currentReviewBuild.output.some(entry=>entry.fileName===storyDirectorOutput && entry.facadeModuleId===storyDirectorSource))
 throw Error('스토리 연출 모듈을 찾을 수 없습니다.');
const reviewManifestValue={schemaVersion:2,componentModules:{'battlefield-layout':currentBattleEntry.fileName},kind:UI_REVIEW_MANIFEST_KIND,sourceCommit:reviewSourceCommit,sourceDirty:process.env.UI_REVIEW_SOURCE_DIRTY===DIRTY_SOURCE_FLAG,createdAt:reviewStartedTime,pages:reviewCatalogValue.pages,files:collectReviewFiles(reviewOutputRoot)};
const matchingReviewBundle=findMatchingReviewBundle(resolveReviewPath('.tmp'),reviewManifestValue);
if(matchingReviewBundle){
 // 이번 실행에서 만든 미게시 빌드만 폐기한다.
 rmSync(reviewOutputRoot,{recursive:true});
 rmdirSync(resolveReviewPath(reviewOutputRoot,".."));
}else{
 shareReviewAssets(resolveReviewPath('.tmp'),reviewOutputRoot,reviewManifestValue.files);
 writeFileSync(resolveReviewPath(reviewOutputRoot,'manifest.json'),JSON.stringify(reviewManifestValue,null,2)+'\n');
}
console.log(`${new Date().toISOString()}/ui-review/complete ${matchingReviewBundle??reviewOutputRoot}`);
