import MiniMaxMusicPage from "./MiniMaxMusicPage.jsx";
import StoryEditor from "./StoryEditor.jsx";
import ManagementLookupPage, {lookupPages} from "./ManagementLookupPage.jsx";
import "./equal-blocks.js";
import AgentHubPanel from "./AgentHubPanel.jsx";
import AudioHistoryPage from "./AudioHistoryPage.jsx";
import DwposeHistoryPage from "./DwposeHistoryPage.jsx";
import KimodoHistoryPage from "./KimodoHistoryPage.jsx";
import MiniMaxVideoHistoryPage from "./MiniMaxVideoHistoryPage.jsx";
import KimodoPage from "./KimodoPage.jsx";
import BillboardCatalog from "./BillboardCatalog.jsx";
import SpriteSheetEditor from "./SpriteSheetEditor.jsx";
import SpritePaletteTool from "./ui/character_animation/palette/SpritePaletteTool.jsx";
import EffectEditor from "./EffectEditor.jsx";
import BuildingEditor from "./BuildingEditor.jsx";
import MapReview from "./MapReview.jsx";
import BattlefieldReview from "./BattlefieldReview.jsx";
import MiniMaxH3Page from "./MiniMaxH3Page.jsx";
import MiniMaxH3Ref2VAPage from "./MiniMaxH3Ref2VAPage.jsx";
import {minimaxProfiles} from './minimaxProfiles.mjs';
import MiniMaxH3ImagePage from "./MiniMaxH3ImagePage.jsx";
import MiniMaxImageHistoryPage from "./MiniMaxImageHistoryPage.jsx";
const MiniMaxH3MannequinPage = props => <MiniMaxH3ImagePage {...props} mannequin/>;
const minimaxProfilePages = Object.fromEntries(Object.keys(minimaxProfiles).map(profile => [
  'minimax-h3-'+profile+'-generator', props => <MiniMaxH3ImagePage {...props} profile={profile}/>
]));
const MiniMaxH3BuildingPage = props => <MiniMaxH3ImagePage {...props} building/>;
import WriterPage from "./WriterPage.jsx";
import SoundEffectPage, {HeartmulaPage} from "./SoundEffectPage.jsx";
import DwposePage from "./DwposePage.jsx";
import ModelPage from "./ModelPage.jsx";
import TranslationPage from "./TranslationPage.jsx";
import WorldMap from "./WorldMap.jsx";

import React from "react";
import HermesProjectChat from "./HermesProjectChat.jsx";
import {createRoot} from "react-dom/client";

const managementPageByPath = {
  "/management/frame/agent-hub": AgentHubPanel,
  "/management/frame/kimodo-generator": KimodoPage,
  "/management/frame/kimodo-history": KimodoHistoryPage,
  "/management/assistant/kimodo": KimodoPage,
  "/management/frame/effect-editor": EffectEditor,
  "/management/frame/story-editor": StoryEditor,
  "/management/frame/sprite-sheet-editor": SpriteSheetEditor,
  "/management/frame/sprite-palette-tool": SpritePaletteTool,
  "/management/assistant/sprite-sheets": SpriteSheetEditor,
  "/management/assistant/effects": EffectEditor,
  "/management/frame/building-editor": BuildingEditor,
  "/management/frame/asset-editor": BillboardCatalog,
  "/management/assistant/billboards": BillboardCatalog,
  "/management/assistant/buildings": BuildingEditor,
  "/management/assistant/field-map": MapReview,
  "/management/assistant/town-map": MapReview,
  "/management/assistant/battlefield": BattlefieldReview,
  "/management/frame/battlefield-renderer": () => <BattlefieldReview targetReview/>,
  "/management/frame/minimax-h3-video-history": MiniMaxVideoHistoryPage,
  "/management/frame/minimax-h3-i2v-generator": MiniMaxH3Page,
  "/management/frame/minimax-h3-ref2va-generator": MiniMaxH3Ref2VAPage,
  "/management/frame/minimax-h3-image-history": MiniMaxImageHistoryPage,
  ...Object.fromEntries(Object.entries(minimaxProfilePages).map(([name,page]) => ["/management/frame/"+name,page])),
  "/management/frame/minimax-h3-image-generator": MiniMaxH3ImagePage,
  "/management/frame/minimax-h3-building-generator": MiniMaxH3BuildingPage,
  "/management/frame/minimax-h3-mannequin-generator": MiniMaxH3MannequinPage,
  "/management/frame/hermes-agent/documents": WriterPage,
  "/management/frame/writer-agent": WriterPage,
  "/management/frame/audio-history": AudioHistoryPage,
  "/management/frame/music-minimax": MiniMaxMusicPage,
  "/management/frame/music-heartmula": HeartmulaPage,
  "/management/assistant/heartmula": HeartmulaPage,
  "/management/frame/sfx-dasheng-audiogen": SoundEffectPage,
  "/management/assistant/sound-effect": SoundEffectPage,
  "/management/assistant/dwpose": DwposePage,
  "/management/frame/dwpose-generator": DwposePage,
  "/management/frame/dwpose-history": DwposeHistoryPage,
  "/management/assistant/models": ModelPage,
  "/management/frame/model-management": ModelPage,
  "/management/frame/world-map": WorldMap,
  "/management/frame/prompt-translation": TranslationPage,
  "/management/assistant/translation": TranslationPage,
};

// 전용 화면 경로가 우선이다. 대화 화면에서만 기존 panel 링크를 조회 페이지로 해석한다.
function selectManagementScreen({pathname, search}) {
  const normalizedPagePath = pathname.replace(/\/$/, "");
  const SelectedManagementPage = managementPageByPath[normalizedPagePath] || HermesProjectChat;
  if (SelectedManagementPage !== HermesProjectChat) return <SelectedManagementPage/>;

  const pageQueryParameters = new URLSearchParams(search);
  const legacyCapabilitiesPanel = pageQueryParameters.get("panel") === "capabilities";
  const requestedPageId = pageQueryParameters.get("page") || (legacyCapabilitiesPanel ? "capabilities" : "");
  const selectedLookupPage = lookupPages.find(lookupPageEntry => lookupPageEntry.id === requestedPageId);
  return selectedLookupPage ? <ManagementLookupPage page={selectedLookupPage}/> : <HermesProjectChat/>;
}

createRoot(document.getElementById("root")).render(selectManagementScreen(location));
