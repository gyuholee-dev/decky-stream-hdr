import { ButtonItem, Field, PanelSectionRow } from "@decky/ui";
import { useState } from "react";

import { CollapseIcon, ExpandIcon } from "./icon";

// A section of the panel that can be opened and closed: a centered title with a small arrow button under it.
// Whether it is open is remembered; it is closed until the user opens it.
export function usePersistentOpen(key: string) {
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(key) === "true";
    } catch {
      return false;
    }
  });
  const toggle = () => {
    setOpen(!open);
    try {
      localStorage.setItem(key, String(!open));
    } catch {
      // Without storage the section simply starts closed next time.
    }
  };
  return [open, toggle] as const;
}

interface HeaderProps {
  title: string;
  open: boolean;
  disabled: boolean;
  onToggle: () => void;
}

// The title and the arrow button of a section. The rows of the section follow it.
export function GroupHeader({ title, open, disabled, onToggle }: HeaderProps) {
  return (
    <>
      <style>{".streamhdr-collapse button { height: 24px !important; min-height: 24px !important; padding: 0 !important; display: flex !important; align-items: center !important; justify-content: center !important; } .streamhdr-collapse-title > div { padding-bottom: 0 !important; }"}</style>
      <PanelSectionRow>
        <div className="streamhdr-collapse-title">
          <Field
            // Only this title is centered; the label takes the whole row so that it can be.
            label={<div style={{ width: "100%", textAlign: "center" }}>{title}</div>}
            childrenLayout="below"
            bottomSeparator="none"
          />
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <div className="streamhdr-collapse">
          <ButtonItem layout="below" bottomSeparator={open ? "none" : "standard"} disabled={disabled} onClick={onToggle}>
            {open ? <CollapseIcon /> : <ExpandIcon />}
          </ButtonItem>
        </div>
      </PanelSectionRow>
    </>
  );
}
