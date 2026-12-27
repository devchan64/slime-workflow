import { receiptState } from './proposalReceiptStatus.mjs';
import {validVideoJobId} from './videoJobId.mjs';

export function classifyVideoReceipt(response,id,service){
  const receipt=response?.receipt;
  if(receipt?.request_id!==id || receipt.service!==service)throw new Error('접수 기록이 일치하지 않습니다.');
  if(receipt.state===receiptState.notFound)return {state:receiptState.editing,id};
  if(receipt.state===receiptState.accepted && validVideoJobId(receipt.job_id))return {state:receiptState.accepted,id,job:receipt.job_id};
  return {state:receiptState.unknown,id};
}
