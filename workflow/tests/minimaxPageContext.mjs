// 페이지 일부만 실행하는 VM에도 실제 화면의 입력·접수 계약을 제공한다.
import * as proposalIds from '../../gui/generationProposalIds.mjs';
import {receiptState} from '../../gui/proposalReceiptStatus.mjs';
import {managementCommandIds, managementServiceIds} from '../../gui/managementIds.mjs';
import {REQUIRED_DESCRIPTION_FIELD} from '../../gui/ref2vaPromptFields.mjs';

export const minimaxPageContext = {
  ...proposalIds, receiptState, managementCommandIds, managementServiceIds, REQUIRED_DESCRIPTION_FIELD,
};
