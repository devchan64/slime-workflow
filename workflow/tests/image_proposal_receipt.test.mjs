import test from 'node:test';
import assert from 'node:assert/strict';
import {imageProposalRequestId} from '../../gui/imageProposalReceipt.mjs';

test('a proposal shares a receipt across tabs but separates sessions and services', async () => {
  const session='a'.repeat(32), job='2026-11-22_09-33-14-f9df6f1e';
  const first=await imageProposalRequestId(session,job,'minimax-h3-image');
  assert.equal(first,'flux_e0fbba778e3bf72dfc135fe1b122045c1986dac68cd01fb219a8352f0e05e1c7');
  assert.match(first,/^flux_[a-f0-9]{64}$/);
  assert.equal(first,await imageProposalRequestId(session,job,'minimax-h3-image'));
  assert.notEqual(first,await imageProposalRequestId('b'.repeat(32),job,'minimax-h3-image'));
  assert.notEqual(first,await imageProposalRequestId(session,job,'minimax-h3-i2v'));
  await assert.rejects(imageProposalRequestId(session,'../bad','minimax-h3-image'));
});

test('an insecure browser receives an actionable error instead of submitting', async () => {
  const descriptor=Object.getOwnPropertyDescriptor(globalThis,'crypto');
  try {
    Object.defineProperty(globalThis,'crypto',{value:{},configurable:true});
    await assert.rejects(imageProposalRequestId('a'.repeat(32),'2026-11-22_09-33-14-f9df6f1e','minimax-h3-image'),/localhost 또는 HTTPS/);
  } finally {
    Object.defineProperty(globalThis,'crypto',descriptor);
  }
});

test('FLUX proposal must belong to the same unchanged session and job',async()=>{
  const {verifyImageProposal}=await import('../../gui/imageProposalReceipt.mjs');
  const session='a'.repeat(32),job='2026-11-18_00-00-00-12345678',snapshot='b'.repeat(64);
  const scope={session,job,snapshot,offset:0};
  const proposal={service:'minimax-h3-image',prompt:'test',steps:16};
  const page={id:session,offset:0,snapshot,messages:[{job_id:job,session_job_unique:true,job:{status:{status:'completed'},final_response:'HERMES_IMAGE_PROPOSAL'}}]};
  let latest=proposal;
  const command=async(_service,name)=>name==='hermes-session-view'?page:{job_id:job,proposal:latest};
  assert.deepEqual(await verifyImageProposal(command,scope),proposal);
  await verifyImageProposal(command,scope,proposal);
  latest={...proposal,prompt:'changed'};
  await assert.rejects(verifyImageProposal(command,scope,proposal),/변경/);
  latest=proposal;page.messages[0].session_job_unique=false;
  await assert.rejects(verifyImageProposal(command,scope,proposal),/확인할 수 없습니다/);
});


test('MiniMax proposal identifiers match the gateway receipt contract',async()=>{
  assert.equal(await imageProposalRequestId('a'.repeat(32),'2026-11-24_10-00-00-12345678','minimax-h3-image'),
    'flux_8ea9de353c6e763076102d659ccdde42cea293e9f92f423142143ae51fdcdedc');
  assert.match(await imageProposalRequestId('a'.repeat(32),'2026-11-24_10-00-00-12345678','minimax-h3-i2v'),/^flux_[a-f0-9]{64}$/);
});
