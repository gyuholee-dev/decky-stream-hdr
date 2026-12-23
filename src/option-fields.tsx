import { PanelSectionRow, SliderField, ToggleField } from "@decky/ui";
import { useRef } from "react";
import options from "streamhdr-options";

import { setOption, Status } from "./api";
import { KeepAll } from "./keep-all";
import type { View } from "./view";

// What a field needs from the panel: the current status, what is locked, and a way to show a change at once and
// send it on.
export interface FieldContext {
  status: Status;
  view: View;
  change: (patch: Partial<Status>, request: Promise<Status>) => void;
}

type SliderName = "paper_white" | "contrast" | "gamma" | "saturation";

interface Texts {
  label: string;
  description: string;
}

// The range, step, default and "frozen during a stream" of every option come from options.json, the same
// file the backend uses, so they cannot drift apart. Only the texts and the unit are decided here.
type ToggleName = "hdr_enabled" | "lsfg_enabled" | "upscale_enabled" | "freeze_enabled";

// `unavailable` shows the switch off and greyed out, for something this device cannot do.
export function OptionToggle({ name, status, view, change, label, description, unavailable }: FieldContext & Texts & { name: ToggleName; unavailable?: boolean }) {
  const drawnOn = view.demo && (name === "hdr_enabled" || name === "lsfg_enabled");
  return (
    <PanelSectionRow>
      <ToggleField
        label={label}
        description={<KeepAll>{description}</KeepAll>}
        // While locked, HDR is shown off: the stream does not get it.
        checked={drawnOn || (!unavailable && !(view.lockAll && name === "hdr_enabled") && status[name])}
        disabled={view.lockAll || unavailable || (view.lockStreamFrozen && options[name].frozenWhileStreaming)}
        // In the demo state HDR and frame generation are only drawn as on, so pressing them must not change the real setting.
        onChange={(enabled: boolean) => {
          if (!drawnOn) change({ [name]: enabled }, setOption(name, enabled));
        }}
      />
    </PanelSectionRow>
  );
}

// The slider prints the value as a plain number (1.1, 1.15, 1). The unit text that follows the number is used to pad it to a
// fixed number of decimals, so that 1.10 and 1.00 are shown instead.
function paddingZeros(shown: number, decimals: number): string {
  const plain = String(shown);
  const padded = shown.toFixed(decimals);
  return padded.startsWith(plain) ? padded.slice(plain.length) : "";
}

export function OptionSlider({ name, suffix, status, view, change, label, description }: FieldContext & Texts & { name: SliderName; suffix?: string }) {
  const spec = options[name];
  const scale = spec.scale ?? 1; // gamma is stored in hundredths and shown as the plain number
  const shown = status[name] / scale;
  const decimals = Math.round(Math.log10(scale)); // gamma: 2 (1.00); the whole-number options: 0
  // Steam's slider remembers the last value it reported and does not report that one again, also after the value
  // was changed from outside (a game's profile switched on or off, Reset All Settings): the first presses back to it
  // then only make the sound. A slider whose value changed from outside is therefore made anew.
  const own = useRef({ value: status[name], generation: 0 });
  if (status[name] !== own.current.value) own.current = { value: status[name], generation: own.current.generation + 1 };
  return (
    <PanelSectionRow>
      <SliderField
        key={own.current.generation}
        label={label}
        description={<KeepAll>{description}</KeepAll>}
        value={shown}
        disabled={view.lockAll || (view.lockStreamFrozen && spec.frozenWhileStreaming)}
        min={spec.min / scale}
        max={spec.max / scale}
        step={spec.step / scale}
        resetValue={spec.default / scale}
        showValue
        valueSuffix={decimals > 0 ? paddingZeros(shown, decimals) : suffix}
        onChange={(next: number) => {
          const stored = Math.round(next * scale);
          own.current.value = stored;
          change({ [name]: stored }, setOption(name, stored));
        }}
      />
    </PanelSectionRow>
  );
}
