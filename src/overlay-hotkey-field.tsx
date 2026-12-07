import { DropdownItem, PanelSectionRow } from "@decky/ui";

import { KeepAll } from "./keep-all";
import { DEFAULT_HOTKEY, useOverlayHotkey } from "./overlay-hotkey";
import { strings } from "./strings";

// The row that sets the streaming menu button.
// It is frozen during a stream: the client reads the button only when it starts, so a change would not apply.
export function OverlayHotkey({ locked }: { locked: boolean }) {
  const { hotkey, setHotkey } = useOverlayHotkey();
  const options = [
    { data: "auto", label: strings.overlayHotkeyAuto },
    { data: "start", label: strings.overlayHotkeyStart },
    { data: "back", label: strings.overlayHotkeyBack },
    { data: "guide", label: strings.overlayHotkeyGuide },
    { data: "y", label: strings.overlayHotkeyY },
    { data: "none", label: strings.overlayHotkeyNone },
  ];
  return (
    <PanelSectionRow>
      <DropdownItem
        label={strings.overlayHotkeyLabel}
        description={<KeepAll>{strings.overlayHotkeyDescription}</KeepAll>}
        rgOptions={options}
        selectedOption={hotkey ?? DEFAULT_HOTKEY}
        disabled={locked}
        onChange={(option) => setHotkey(option.data)}
      />
    </PanelSectionRow>
  );
}
