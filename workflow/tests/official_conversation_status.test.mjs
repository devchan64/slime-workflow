import {test} from 'node:test';
import assert from 'node:assert/strict';
import {officialTurnMessages,validOfficialStatus} from '../../gui/officialConversationStatus.mjs';
import {validSessionViewPage} from '../../gui/sessionViewPage.mjs';

test('공식 접수는 마지막 기록과 현재 상태를 구분한다',()=>{
  const messages=officialTurnMessages('1','질문',{state:'received',receipt_status:'queued'});
  assert.equal(messages[0].content,'질문');
  assert.match(messages[1].content,/기록된 접수 상태: 대기/);
  assert.match(messages[1].content,/현재 상태는 별도로/);
  assert.equal(officialTurnMessages('1','질문',{state:'answer_recorded'}).length,1);
});

test('손상된 상태는 완료로 해석하지 않는다',()=>{
  assert.equal(validOfficialStatus({state:'received',receipt_status:'invented'}),false);
  assert.equal(validOfficialStatus({state:'answer_recorded',other:true}),false);
  assert.match(officialTurnMessages('1','질문',{})[1].content,/확인할 수 없습니다/);
});

test('대화 페이지는 공식 상태를 검증하고 구버전 응답을 허용한다',()=>{
  const id='a'.repeat(32), snapshot='b'.repeat(64);
  const base={id,messages:[{text:'질문',official_status:{state:'sending'}}],message_count:1,offset:0,next_offset:null,snapshot,official_binding:{state:'attached'}};
  assert.equal(validSessionViewPage(base,id,null,6),true);
  assert.equal(validSessionViewPage({...base,official_binding:{state:'bad'}},id,null,6),false);
  assert.equal(validSessionViewPage({...base,messages:[{text:'질문',official_status:{state:'received',receipt_status:'bad'}}]},id,null,6),false);
  assert.equal(validSessionViewPage({...base,official_binding:undefined,messages:[{text:'기존 메시지'}]},id,null,6),true);
});
