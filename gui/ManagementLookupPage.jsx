import GameAdmin from "./ui/game_admin/GameAdmin.jsx";
import CombatReviewPanel from "./CombatReviewPanel.jsx";
import React, {useState} from "react";
import CapabilitySearch from "./CapabilitySearch.jsx";
import ServiceRegistry from "./ServiceRegistry.jsx";
import ContentDatabaseStatus from "./ContentDatabaseStatus.jsx";
import usePageTitle from "./usePageTitle.js";

export {managementLookupPages as lookupPages} from "./managementLookupPages.mjs";

export default function ManagementLookupPage({page}) {
  const params = new URLSearchParams(location.search);
  const [search,setSearch] = useState(()=>params.get("search") || "");
  const conversation = new URL("/management/frame/hermes-agent/",location.origin);
  conversation.searchParams.set("project","ws_slime");
  usePageTitle(page.label,false);

  function chooseCommand(label,command) {
    const key = "ws_slime-command-draft";
    const draft = sessionStorage.getItem(key);
    sessionStorage.setItem(key,[draft,"사용할 도구: "+label+" ("+command+")\n"].filter(Boolean).join("\n"));
    location.assign(conversation.href);
  }

  return <article className="generator-page-common management-lookup-page">
    <a href={conversation.href}>헤르메스 대화로 돌아가기</a>
    <h1>{page.label}</h1>
    {page.id!=="content" && page.id!=="combat" && <label>{page.id==="services" ? "서비스 검색" : "명령 검색"}
      <input type="search" maxLength={100} value={search} onChange={event=>setSearch(event.target.value)}/>
    </label>}
    {page.id==="capabilities" && <CapabilitySearch search={search} choose={chooseCommand}/>}
    {page.id==="services" && <ServiceRegistry query={search}/>}
    {page.id==="combat" && <><GameAdmin/><CombatReviewPanel/></>}
    {page.id==="content" && <a href="?page=combat">검수 캐릭터 전투 진단</a>}
    {page.id==="content" && <ContentDatabaseStatus/>}
  </article>;
}
