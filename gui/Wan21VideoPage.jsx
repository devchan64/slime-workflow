import React, {useState} from "react";
import GeneratorHistory from "./GeneratorHistory.jsx";
import MediaJobResult from "./MediaJobResult.jsx";
import usePageTitle from "./usePageTitle.js";

function WanArchive({service,title,embedded=false,session:embeddedSession=""}) {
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
export function Wan21T2VPage(props){return <WanArchive {...props} service="wan21-t2v" title="Wan 2.1 T2V 이력"/>;}
export function Wan21I2VPage(props){return <WanArchive {...props} service="wan21-i2v" title="Wan 2.1 I2V 이력"/>;}
export function FunControlArchive(props){return <WanArchive {...props} service="wan22-fun-control" title="Wan Fun Control 이력"/>;}
export function VaceArchive(props){return <WanArchive {...props} service="wan22-vace" title="Wan VACE 이력"/>;}
export function I2VArchive(props){return <WanArchive {...props} service="wan22-i2v" title="Wan 2.2 I2V 이력"/>;}
export function AnimateArchive(props){return <WanArchive {...props} service="wan22-animate2" title="Wan Animate-2 이력"/>;}
