import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {untilAborted} from '../../gui/managementCommand.js';
import {requestErrorMessage} from '../../gui/requestError.mjs';

test('이미지 입력 자동 확인은 연결된 폼만 준비하고 오류를 표시한다',async()=>{
 const source=readFileSync(new URL('../../gui/ImageProposal.jsx',import.meta.url),'utf8');
 const start=source.indexOf('    async function refresh()');const end=source.indexOf('    refresh();',start);const code=source.slice(start,end);assert.ok(start>=0&&end>start);
 let prepared=null,error='',calls=[];const job='2026-12-03_18-14-48-6d040c72';
 const context=vm.createContext({active:true,archived:false,timer:null,attempts:0,controller:new AbortController(),session:'s',job,snapshot:'h',offset:0,untilAborted,requestErrorMessage,managementCommand:async(_s,command)=>{calls.push(command);return command==='hermes-minimax-form-list'?{forms:[]}:{source_job_id:job,service:'minimax-h3-image',revision:1};},verifyFluxProposal:async()=>({service:'minimax-h3-image'}),setPollError:value=>error=value,setPrepared:value=>prepared=value,setProposal:()=>{},setTimeout:()=>1,clearTimeout:()=>{}});
 vm.runInContext(code,context);await context.refresh();assert.deepEqual(calls,['hermes-minimax-form-list','hermes-minimax-form-prepare']);assert.equal(prepared.source_job_id,job);assert.equal(error,'');
});
