import ReportReview from "./ui/ReportReview.jsx";
import {COMMAND_DRAFT_STORAGE_KEY, chatQuery, PROJECT_ID} from './projectChatNavigation.mjs';
import {lookupId, lookupQuery} from "./managementLookupPages.mjs";
import GameAdmin from "./ui/game_admin/GameAdmin.jsx";
import CombatReviewPanel from "./CombatReviewPanel.jsx";
import React, {useState} from "react";
import CapabilitySearch from "./CapabilitySearch.jsx";
import ServiceRegistry from "./ServiceRegistry.jsx";
import ContentDatabaseStatus from "./ContentDatabaseStatus.jsx";
import usePageTitle from "./usePageTitle.js";

export {managementLookupPages as lookupPages} from "./managementLookupPages.mjs";

const PROJECT_CONVERSATION_PATH = `/management/frame/hermes-agent/?${chatQuery.project}=${PROJECT_ID}`;

export default function ManagementLookupPage({page}) {
  const [lookupSearchText, setLookupSearchText] = useState(
    () => new URLSearchParams(location.search).get("search") || ""
  );
  const projectConversationUrl = new URL(PROJECT_CONVERSATION_PATH, location.origin);
  const showLookupSearch = page.id !== lookupId.content && page.id !== lookupId.combat && page.id !== lookupId.reports;
  usePageTitle(page.label, false);

  // 기존 초안을 보존한다. 저장에 실패하면 현재 화면에 머물고, 명령은 여기서 실행하지 않는다.
  function appendCommandToDraft(commandDisplayLabel, capabilityCommandId) {
    const previousConversationDraft = sessionStorage.getItem(COMMAND_DRAFT_STORAGE_KEY);
    const selectedCommandLine = `사용할 도구: ${commandDisplayLabel} (${capabilityCommandId})\n`;
    const updatedConversationDraft = [previousConversationDraft, selectedCommandLine].filter(Boolean).join("\n");
    sessionStorage.setItem(COMMAND_DRAFT_STORAGE_KEY, updatedConversationDraft);
    location.assign(projectConversationUrl.href);
  }

  return <article className="generator-page-common management-lookup-page">
    {page.id !== lookupId.reports && <a href={projectConversationUrl.href}>헤르메스 대화로 돌아가기</a>}
    <h1>{page.label}</h1>
    {page.id===lookupId.reports && <ReportReview/>}
    {showLookupSearch && <label>{page.id===lookupId.services ? "서비스 검색" : "명령 검색"}
      <input type="search" maxLength={100} value={lookupSearchText} onChange={searchInputEvent => setLookupSearchText(searchInputEvent.target.value)}/>
    </label>}
    {page.id===lookupId.capabilities && <CapabilitySearch search={lookupSearchText} choose={appendCommandToDraft}/>}
    {page.id===lookupId.services && <ServiceRegistry query={lookupSearchText}/>}
    {page.id===lookupId.combat && <><GameAdmin/><CombatReviewPanel/></>}
    {page.id===lookupId.content && <a href={lookupQuery(lookupId.combat)}>검수 캐릭터 전투 진단</a>}
    {page.id===lookupId.content && <ContentDatabaseStatus/>}
  </article>;
}
