import {useState} from "react";

const turboStepOptions=[4,5,7,8,9];

export default function useMiniMaxSteps(defaultSteps){
  const [settings,setSettings]=useState({turbo:true,steps:defaultSteps});
  function setSteps(steps){
    setSettings(current=>({...current,steps}));
  }
  function changeTurboMode(turbo){
    setSettings(current=>{
      if(current.turbo===turbo)return current;
      const initial=turbo && !turboStepOptions.includes(current.steps) ? defaultSteps : current.steps;
      return {turbo,steps:current.otherSteps ?? initial,otherSteps:current.steps};
    });
  }
  function restoreSteps(steps,turbo){
    setSettings({steps,turbo});
  }
  return {...settings,setSteps,changeTurboMode,restoreSteps};
}
