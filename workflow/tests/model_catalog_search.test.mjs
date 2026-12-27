import { backupOperation } from '../../gui/modelBackupIds.mjs';
import * as managementRequestIds from '../../gui/managementIds.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {cleanupCandidates, duplicateObservationCounts, installationJobs, partialDownloadCandidates, preferredCurrentInstallation, relatedActivity, searchCatalog, sortCatalog, validCatalogOverview, validCatalogHistory, validCatalogVerification, withObservedPartialDownloads} from '../../gui/modelCatalogSearch.mjs';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {untilAborted} from '../../gui/managementCommand.js';
import {requestErrorMessage} from '../../gui/requestError.mjs';

test('동일 내용 조사에서 일치·불일치·확인 불가를 분리한다',()=>{
  assert.deepEqual(duplicateObservationCounts([{state:'matches'},{state:'matches'},{state:'different'},{state:'unavailable'}]),
    {matches:2,different:1,unavailable:1});
  assert.deepEqual(duplicateObservationCounts([]),{matches:0,different:0,unavailable:0});
});

test('정리 요약은 같은 설치 경로의 관측만 합치고 보존 원본의 현재 백업을 구분한다', () => {
  const result={components:[{declaration:{id:'m',label:'M',path:'model',services:['generator']},
    presence:{local_present:true,snapshot_present:true},restore_record:{snapshot_id:'current'},
    storage_observation:{partial_files:2,partial_allocated_bytes:1024},
    alternate_installations:[{path:'retained/model',retained_original:true,storage_observation:{allocated_bytes:2048}}]}],
    duplicate_survey:{groups:[{paths:[{path:'model/a',state:'matches',services:['other'],snapshot_present:true},
      {path:'other/a',state:'matches',services:[],snapshot_present:false}]}]}};
  const rows=cleanupCandidates(result);
  const model=rows.find(row=>row.path==='model');
  assert.deepEqual(model.reasons,['미완료 확장자','동일 내용 조사']);
  assert.deepEqual(model.services,['generator','other']);
  assert.equal(model.partial.partial_allocated_bytes,1024);
  assert.equal(model.duplicates.length,1);
  const retained=rows.find(row=>row.path==='retained/model');
  assert.equal(retained.target,'model');assert.equal(retained.current,'model');
  assert.equal(retained.restore.snapshot_id,'current');
  assert.equal(rows.find(row=>row.path==='other').snapshot,false);
  assert.deepEqual(cleanupCandidates({components:[],duplicate_survey:null}),[]);
});

test('미완료 후보는 동일 설치 경로를 합치고 직접 백업 대상의 상태를 연결한다', () => {
  const observation={partial_files:2,partial_allocated_bytes:100};
  const component={declaration:{id:'m',label:'Model',path:'old',services:['worker']},presence:null,
    alternate_installations:[{path:'new',backup_target:'catalog-m',storage_observation:observation,snapshot_present:false},
      {path:'new',backup_target:'new',storage_observation:observation,snapshot_present:true},
      {path:'retained',retained_original:true,storage_observation:observation}]};
  const candidates=partialDownloadCandidates([component]);
  assert.equal(candidates.length,1);
  assert.equal(candidates[0].backup_target,'new');
  assert.equal(candidates[0].snapshot_present,true);
  assert.equal(candidates[0].storage_observation.partial_allocated_bytes,100);
});

test('이관된 설치본은 같은 경로의 직접 백업 대상을 우선한다', () => {
  const alias={path:'new',backup_target:'catalog-model',local_present:true,snapshot_present:false};
  const direct={path:'new',backup_target:'new',local_present:true,snapshot_present:true};
  const another={path:'other',backup_target:'other',local_present:true};
  assert.equal(preferredCurrentInstallation([alias,direct,another]),direct);
  assert.equal(preferredCurrentInstallation([alias,another]),alias);
  assert.equal(preferredCurrentInstallation([{...direct,local_present:false}]),undefined);
});

test('미완료 확장자 필터는 실제 조사된 설치본만 포함한다',()=>{
  const noSurvey={id:'unknown'}, empty={id:'empty',storage_observation:{partial_files:0}},
    observed={id:'partial',storage_observation:{partial_files:2}},
    moved={id:'moved',alternate_installations:[{storage_observation:{partial_files:1}}]};
  assert.deepEqual(withObservedPartialDownloads([noSurvey,empty,observed,moved]),[observed,moved]);
});

test('카탈로그 조회 지연은 중복을 막고 이전 결과를 유지하며 재시도한다', async () => {
  const source=readFileSync(new URL('../../gui/ModelCatalog.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function load()'),end=source.indexOf('  const visibleComponents=',start);
  for(const delayed of ['catalog-overview','backup-verify-history','backup-verify-status']) {
    let timeout,error='',busy=false,calls=0,slow=true,result='old';
    const requestRef={current:null};
    const component={declaration:{id:'test',label:'테스트',kind:'model',path:'test',services:[]},alternate_installations:[{path:'retained/test',retained_original:true},{path:'target',local_present:true,backup_target:'target'}]};
    const response={components:[component],unclassified:[]};
    const context=vm.createContext({...managementRequestIds, backupOperation, VERIFICATION_UNAVAILABLE: 'unavailable', AbortController,untilAborted,requestErrorMessage,cleanupCandidates,validCatalogOverview,validCatalogHistory,validCatalogVerification,preferredCurrentInstallation,requestRef,setTimeout:fn=>(timeout=fn,1),clearTimeout:()=>{},setBusy:value=>busy=value,setError:value=>error=value,setJobs:()=>{},setJobsError:()=>{},setVerificationRecords:()=>{},setResult:value=>result=value,setCheckedAt:()=>{},managementCommand:(_service,command)=>{calls++;if(slow && command===delayed)return new Promise(()=>{});return Promise.resolve(command==='catalog-overview' ? response : command==='backup-verify-history' ? {records:[{model:'target',operation:'verify',job_id:'job'}]} : {job_id:'job',model:'target',status:'completed'});}});
    vm.runInContext(source.slice(start,end),context);
    const first=context.load();await context.load();await new Promise(done=>setImmediate(done));const initialCalls=calls;
    timeout();await first;assert.match(error,/시간이 초과/);assert.equal(busy,false);assert.equal(result,'old');assert.equal(requestRef.current,null);
    slow=false;await context.load();assert.equal(result,response);assert.ok(calls>initialCalls);assert.equal(error,'');
  }
});

test('손상된 카탈로그 항목은 화면에 적용하지 않는다',()=>{
  const item={declaration:{id:'a',label:'모델',kind:'model',path:'a',services:[]}};
  const valid={components:[item],unclassified:[]};
  assert.equal(validCatalogOverview(valid),true);
  for(const value of [{...valid,components:[{}]},{...valid,components:[{...item,declaration:{...item.declaration,services:null}}]},{...valid,components:[{...item,declaration:{...item.declaration,source:{invalid:true}}}]},{...valid,components:[{...item,alternate_installations:null}]},{...valid,components:[{...item,installation_metadata:{declared_sources:'invalid'}}]},{...valid,activity:{queue:{status:'available'}}},{...valid,unclassified_nested:[{}]},{...valid,unclassified:[{name:{}}]}])assert.equal(validCatalogOverview(value),false);
});

test('부분 파일 대조 기록의 잘못된 크기와 상태를 거부한다',()=>{
  const base={components:[],unclassified:[]};
  const item={model:'model',final_path:'model/weight',partial_path:'model/.cache/part.incomplete',status:'matches',prefix_bytes:12,final_bytes:24};
  const survey={version:1,observed_at:'then',records:[item]};
  assert.equal(validCatalogOverview({...base,partial_prefix_survey:survey}),true);
  assert.equal(validCatalogOverview({...base,partial_prefix_survey:{...survey,records:[{...item,prefix_bytes:-1}]}}),false);
  assert.equal(validCatalogOverview({...base,partial_prefix_survey:{...survey,records:[{...item,status:'unknown'}]}}),false);
});

test('백업 범위 밖 조사 요약은 형식이 손상되면 표시하지 않는다',()=>{
  const base={components:[],unclassified:[]};
  const survey={observed_at:'then',minimum_bytes_exclusive:100*1024**2,error_count:0,
    groups:[{path:'.local/example',files:1,logical_bytes:100,allocated_bytes:128,changed:0,error_count:0}]};
  assert.equal(validCatalogOverview({...base,external_weight_survey:survey}),true);
  assert.equal(validCatalogOverview({...base,external_weight_survey:{...survey,groups:[{...survey.groups[0],allocated_bytes:'unknown'}]}}),false);
  assert.equal(validCatalogOverview({...base,external_weight_survey:{...survey,error_count:-1}}),false);
});

test('모델별 조사 항목의 화면 표시 형식을 검증한다',()=>{
  const base={components:[],unclassified:[]};
  const observation={allocated_bytes:0,files:1,links:0,errors:0};
  assert.equal(validCatalogOverview({...base,surveyed_model_roots:['model'],surveyed_model_children:[{path:'model/file',storage_observation:observation}]}),true);
  for(const extra of [{surveyed_model_roots:'model'},{surveyed_model_roots:[null]},{surveyed_model_children:{}},{surveyed_model_children:[{path:'model/file',storage_observation:null}]},{surveyed_model_children:[{path:'model/file',storage_observation:{...observation,allocated_bytes:'unknown'}}]}])
    assert.equal(validCatalogOverview({...base,...extra}),false);
  assert.equal(validCatalogOverview({...base,surveyed_model_children:[{path:'model/file',storage_observation:{...observation,partial_files:1}}]}),false);
  assert.equal(validCatalogOverview({...base,surveyed_model_children:[{path:'model/file',storage_observation:{...observation,partial_files:1,partial_allocated_bytes:512}}]}),true);
});

test('카탈로그 형식 오류 뒤 기존 결과를 유지하고 재조회로 복구한다',async()=>{
  const source=readFileSync(new URL('../../gui/ModelCatalog.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function load()'),end=source.indexOf('  const visibleComponents=',start);
  const good={components:[{declaration:{id:'a',label:'모델',kind:'model',path:'a',services:[]}}],unclassified:[]};
  const old={id:'previous'};let response={components:[{}],unclassified:[]},result=old,error='',busy=false;
  const context=vm.createContext({...managementRequestIds, backupOperation, VERIFICATION_UNAVAILABLE: 'unavailable', AbortController,untilAborted,requestErrorMessage,cleanupCandidates,validCatalogOverview,validCatalogHistory,validCatalogVerification,requestRef:{current:null},setTimeout,clearTimeout,
    setBusy:value=>busy=value,setError:value=>error=value,setJobs:()=>{},setJobsError:()=>{},setVerificationRecords:()=>{},setResult:value=>result=value,setCheckedAt:()=>{},
    managementCommand:async(_service,command)=>command==='catalog-overview'?response:{records:[]}});
  vm.runInContext(source.slice(start,end),context);
  await context.load();assert.equal(result,old);assert.match(error,/응답 형식/);assert.equal(busy,false);
  response=good;await context.load();assert.equal(result,good);assert.equal(error,'');assert.equal(busy,false);
});

test('보존 원본은 현재 일반 대상의 검증 이력을 요청한다',async()=>{
  const source=readFileSync(new URL('../../gui/ModelCatalog.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function load()'),end=source.indexOf('  const visibleComponents=',start);
  const component={declaration:{id:'sample',label:'SAMPLE',kind:'model',path:'sample',services:[]},presence:{local_present:true},
    alternate_installations:[{path:'sample',backup_target:'catalog-sample',local_present:true},{path:'retained',retained_original:true}]};
  let requested,records;
  const context=vm.createContext({...managementRequestIds, backupOperation, VERIFICATION_UNAVAILABLE: 'unavailable', AbortController,untilAborted,requestErrorMessage,cleanupCandidates,validCatalogOverview,validCatalogHistory,validCatalogVerification,requestRef:{current:null},setTimeout,clearTimeout,
    setBusy:()=>{},setError:()=>{},setJobs:()=>{},setJobsError:()=>{},setVerificationRecords:value=>records=value,setResult:()=>{},setCheckedAt:()=>{},
    managementCommand:async(_service,command,payload)=>{
      if(command==='catalog-overview')return {components:[component],unclassified:[]};
      if(command==='backup-verify-history')return {records:[{model:'sample',operation:'verify',job_id:'job'}]};
      requested=payload.job_id; return {job_id:'job',model:'sample',status:'completed'};
    }});
  vm.runInContext(source.slice(start,end),context);
  await context.load();
  assert.equal(requested,'job');
  assert.equal(records.sample.model,'sample');
  assert.equal(records['catalog-sample'],undefined);
});

test('후보별 검증은 같은 대상의 최신 검증만 한 번 조회한다',async()=>{
  const source=readFileSync(new URL('../../gui/ModelCatalog.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function load()'),end=source.indexOf('  const visibleComponents=',start);
  const component={declaration:{id:'m',label:'M',kind:'model',path:'model',services:[]},presence:{local_present:true},
    storage_observation:{partial_files:1,partial_allocated_bytes:10},alternate_installations:[{path:'retained/m',retained_original:true}]};
  const catalog={components:[component],unclassified:[]}; let records,requested=[];
  const context=vm.createContext({...managementRequestIds, backupOperation, VERIFICATION_UNAVAILABLE: 'unavailable', AbortController,untilAborted,requestErrorMessage,cleanupCandidates,validCatalogOverview,validCatalogHistory,validCatalogVerification,requestRef:{current:null},setTimeout,clearTimeout,
    setBusy:()=>{},setError:()=>{},setJobs:()=>{},setJobsError:()=>{},setVerificationRecords:value=>records=value,setResult:()=>{},setCheckedAt:()=>{},
    managementCommand:async(_service,command,payload)=>{
      if(command==='catalog-overview')return catalog;
      if(command==='backup-verify-history')return {records:[{model:'model',operation:'sync',job_id:'sync'}, {model:'other',operation:'verify',job_id:'other'}, {model:'model',operation:'verify',job_id:'verify'}]};
      requested.push(payload.job_id);return {job_id:payload.job_id,model:'model',status:'completed'};
    }});
  vm.runInContext(source.slice(start,end),context);await context.load();
  assert.deepEqual(requested,['verify']); assert.equal(records.model.job_id,'verify'); assert.equal(records.other,undefined);
});

test('손상된 백업 이력은 카탈로그와 구분해 실패로 표시한다',async()=>{
  const source=readFileSync(new URL('../../gui/ModelCatalog.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function load()'),end=source.indexOf('  const visibleComponents=',start);
  const catalog={components:[],unclassified:[]};let jobs='old',jobsError='',result=null;
  const context=vm.createContext({...managementRequestIds, backupOperation, VERIFICATION_UNAVAILABLE: 'unavailable', AbortController,untilAborted,requestErrorMessage,cleanupCandidates,validCatalogOverview,validCatalogHistory,validCatalogVerification,requestRef:{current:null},setTimeout,clearTimeout,
    setBusy:()=>{},setError:()=>{},setJobs:value=>jobs=value,setJobsError:value=>jobsError=value,setVerificationRecords:()=>{},setResult:value=>result=value,setCheckedAt:()=>{},
    managementCommand:async(_service,command)=>command==='catalog-overview'?catalog:{records:[{job_id:'job',model:{unexpected:'object'}}]}});
  vm.runInContext(source.slice(start,end),context);await context.load();
  assert.equal(result,catalog);assert.equal(jobs,null);assert.match(jobsError,/조회하지 못했습니다/);
  assert.equal(validCatalogHistory({records:[{job_id:'job',status:'unknown'}]}),true);
});

test('검증 결과는 요청한 작업과 모델에만 연결한다',()=>{
  const result={job_id:'job',model:'target',status:'completed',started_at:'2026-11-25'};
  assert.equal(validCatalogVerification(result,'job','target'),true);
  assert.equal(validCatalogVerification(result,'other','target'),false);
  assert.equal(validCatalogVerification(result,'job','other'),false);
  assert.equal(validCatalogVerification({...result,finished_at:{}},'job','target'),false);
  const detail={...result,target:'canonical',result:{model:'target',target:'canonical',complete:true,comparison_basis:'sha256',files:[{path:'a',status:'verified'}]}};
  assert.equal(validCatalogVerification(detail,'job','target'),true);
  assert.equal(validCatalogVerification({...detail,result:{...detail.result,model:'other'}},'job','target'),false);
  assert.equal(validCatalogVerification({...detail,result:{...detail.result,complete:'false'}},'job','target'),false);
});

test('등록된 서비스에 정확히 일치하는 관측 기록만 연결한다', () => {
  const activity = {queue:{jobs:[{service:'shared', source_service:'sfx-dasheng-audiogen'}, {service:'music-other'}]},
    reservations:{records:[{service:'sfx-dasheng-audiogen'}, {service:'other'}]}};
  const result = relatedActivity(activity, ['sfx-dasheng-audiogen']);
  assert.equal(result.queued.length, 1);
  assert.equal(result.reservations.length, 1);
  assert.equal(relatedActivity(null, []).queued.length, 0);
});

test('설치본의 작업은 다른 경로나 상위 폴더의 작업과 섞지 않는다', () => {
  const jobs = [{model:'models', job_id:'parent'}, {model:'catalog-dasheng-audiogen', job_id:'new'},
    {model:'music', job_id:'old'}, {model:'catalog-dasheng-audiogen', job_id:'older'}];
  assert.deepEqual(installationJobs(jobs, 'catalog-dasheng-audiogen').map(job => job.job_id), ['new', 'older']);
  assert.deepEqual(installationJobs(null, 'catalog-dasheng-audiogen'), []);
});

test('모델과 서비스, 이전·새 설치 경로를 검색하고 모든 검색어를 적용한다', () => {
  const entries = [
    {declaration: {id:'visual', label:'시각 모델', kind:'model', path:'old', source:'provider/model', revision:'abc', services:['sample-image']}, alternate_installations:[{path:'models/visual'}]},
    {declaration: {id:'other', label:'다른 모델', kind:'model', path:'other', services:[]}}
  ];
  assert.deepEqual(searchCatalog(entries, 'SAMPLE models').map(x => x.declaration.id), ['visual']);
  assert.deepEqual(searchCatalog(entries, 'provider other'), []);
  assert.equal(searchCatalog(entries, '').length, 2);
});

test('할당 크기순은 미관측을 마지막에 두고 원본 순서를 변경하지 않는다', () => {
  const entries = [{id:'unknown'}, {id:'small', storage_observation:{allocated_bytes:1}},
    {id:'large', storage_observation:{allocated_bytes:5}}];
  assert.deepEqual(sortCatalog(entries, 'allocated').map(x => x.id), ['large', 'small', 'unknown']);
  assert.deepEqual(entries.map(x => x.id), ['unknown', 'small', 'large']);
});
