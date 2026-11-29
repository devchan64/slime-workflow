import React, {useState} from "react";
import GeneratorHistory from "./GeneratorHistory.jsx";
import MediaJobResult from "./MediaJobResult.jsx";
import usePageTitle from "./usePageTitle.js";

function RetiredWan21Page({mode,embedded=false,session:embeddedSession=""}) {
  const service=`wan21-${mode}`;
  const title=`Wan 2.1 ${mode.toUpperCase()} 실험 종료`;
  const session=embeddedSession || new URLSearchParams(location.search).get("session") || "";
  const [job,setJob]=useState("");
  usePageTitle(title,embedded);
  return <main className={"single-generator-shell"+(embedded ? "" : " generator-page-standalone-shell")}><article className="single-generator-page generator-page-common">
    {!embedded && <a href={"/management/frame/hermes-agent/"+(session?"?"+new URLSearchParams({session}):"")}>헤르메스 대화로 돌아가기</a>}
    <h1 className={embedded ? "embedded-page-title" : undefined}>{title}</h1>
    <p>이 생성기는 폐기되어 새 생성과 작업 재개를 지원하지 않습니다. 기존 작업 이력과 결과는 확인할 수 있습니다.</p>
    <GeneratorHistory service={service} statusCommand="status" card toggleResult openResult={setJob} resultId={job} onCloseResult={()=>setJob("")}
      renderResult={id=><section aria-label="선택한 작업 결과"><MediaJobResult service={service} id={id}/></section>}/>
  </article></main>;
}
export function Wan21T2VPage(props){return <RetiredWan21Page {...props} mode="t2v"/>;}
export function Wan21I2VPage(props){return <RetiredWan21Page {...props} mode="i2v"/>;}
