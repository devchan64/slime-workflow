import React from "react";
import GeneratorSectionCard from "../../../GeneratorSectionCard";
import { focusGeneratorRegion } from "../../../GeneratorSectionNavigation";

export function focusPaletteSection(sectionRef) {
  const card = sectionRef.current;
  if (!card) return;
  card.open = true;
  focusGeneratorRegion(card.querySelector("summary"));
}

export default function PaletteSection({ children, ...props }) {
  return (
    <GeneratorSectionCard defaultOpen {...props}>
      {children}
    </GeneratorSectionCard>
  );
}
