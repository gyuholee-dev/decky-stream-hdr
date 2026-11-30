import { ButtonItem, DropdownItem, Field, PanelSectionRow, useQuickAccessVisible } from "@decky/ui";
import { useEffect, useState } from "react";

import { getStreamInfo, PerformanceOverlay, setVisualization, Status, StreamInfo, Visualization } from "./api";
import { CollapseIcon, ExpandIcon } from "./icon";
import { readOverlay, writeOverlay } from "./overlay";
import { strings } from "./strings";

// Remembers whether the section is open; it is closed until the user opens it.
const OPEN_KEY = "streamhdr.analysis.open";

function usePersistentOpen() {
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(OPEN_KEY) === "true";
    } catch {
      return false;
    }
  });
  const toggle = () => {
    setOpen(!open);
    try {
      localStorage.setItem(OPEN_KEY, String(!open));
    } catch {
      // Without storage the section simply starts closed next time.
    }
  };
  return [open, toggle] as const;
}

const UNKNOWN: StreamInfo = { visualization: null, colorspace: null, codec: null, size: null, peak: null, display_hdr: null, input_gain: null };

// The values that only change outside the plugin are read when the section comes into view and when a
// stream starts or ends; nothing reads them over and over.
function useOutsideValues(open: boolean, streaming: boolean) {
  const visible = useQuickAccessVisible();
  const [info, setInfo] = useState<StreamInfo>(UNKNOWN);
  const [overlay, setOverlay] = useState<PerformanceOverlay | null>(null);

  useEffect(() => {
    if (!open || !visible) return;
    let alive = true;
    setOverlay(readOverlay());
    getStreamInfo()
      .then((current) => alive && setInfo(current))
      .catch(() => alive && setInfo(UNKNOWN));
    return () => {
      alive = false;
    };
  }, [open, visible, streaming]);

  const changeOverlay = (level: PerformanceOverlay) => {
    writeOverlay(level);
    setOverlay(readOverlay());
  };
  const changeVisualization = (mode: Visualization) => {
    setInfo((current) => ({ ...current, visualization: mode }));
    setVisualization(mode)
      .then(setInfo)
      .catch(() => setInfo(UNKNOWN));
  };
  return { info, overlay, changeOverlay, changeVisualization };
}

// One read-only line of the state list. It can be focused so that the pad can scroll down to it.
function StateRow({ label, value }: { label: string; value: string }) {
  return (
    <PanelSectionRow>
      <Field label={label} focusable>
        {value}
      </Field>
    </PanelSectionRow>
  );
}

interface Props {
  status: Status;
}

// The hidden section under the sliders: HDR visualization over the screen, and the plugin's state.
export function AnalysisTools({ status }: Props) {
  const [open, toggle] = usePersistentOpen();
  const { info, overlay, changeOverlay, changeVisualization } = useOutsideValues(open, status.streaming);
  const yesNo = (value: boolean) => (value ? strings.valueYes : strings.valueNo);
  // A value that is not known (no stream, or nothing to read it from) is shown as a dash.
  const known = <T,>(value: T | null | undefined, text: (value: T) => string) => (value == null ? "—" : text(value));
  const options: { data: Visualization; label: string }[] = [
    { data: "off", label: strings.visualizationOff },
    { data: "analysis", label: strings.visualizationAnalysis },
    { data: "heatmap", label: strings.visualizationHeatmap },
    { data: "heatmap_extended", label: strings.visualizationHeatmapExtended },
    { data: "heatmap_classic", label: strings.visualizationHeatmapClassic },
  ];

  const overlayOptions: { data: PerformanceOverlay; label: string }[] = [
    { data: "off", label: strings.overlayOff },
    { data: "icon", label: strings.overlayIcon },
    { data: "details", label: strings.overlayDetails },
  ];

  return (
    <>
      <style>{".streamhdr-collapse button { height: 24px !important; min-height: 24px !important; padding: 0 !important; display: flex !important; align-items: center !important; justify-content: center !important; }"}</style>
      <PanelSectionRow>
        <Field label={strings.analysisTitle} bottomSeparator="none" />
      </PanelSectionRow>
      <PanelSectionRow>
        <div className="streamhdr-collapse">
          <ButtonItem layout="below" bottomSeparator={open ? "none" : "standard"} onClick={toggle}>
            {open ? <CollapseIcon /> : <ExpandIcon />}
          </ButtonItem>
        </div>
      </PanelSectionRow>
      {open && (
        <>
          <PanelSectionRow>
            <DropdownItem
              label={strings.visualizationLabel}
              description={strings.visualizationDescription}
              rgOptions={options}
              selectedOption={info.visualization ?? "off"}
              onChange={(option) => changeVisualization(option.data)}
            />
          </PanelSectionRow>
          {overlay !== null && (
            <PanelSectionRow>
              <DropdownItem
                label={strings.overlayLabel}
                rgOptions={overlayOptions}
                selectedOption={overlay}
                onChange={(option) => changeOverlay(option.data)}
              />
            </PanelSectionRow>
          )}
          <StateRow label={strings.stateStreamingLabel} value={yesNo(status.streaming)} />
          <StateRow label={strings.stateHdrRequestLabel} value={yesNo(status.hdr_active)} />
          <StateRow label={strings.stateWrapperLabel} value={status.wrapper.wrapped && status.wrapper.enabled ? strings.stateWrapperOn : strings.stateWrapperOff} />
          <StateRow label={strings.stateColorspaceLabel} value={known(info.colorspace, String)} />
          <StateRow label={strings.stateCodecLabel} value={known(info.codec, String)} />
          <StateRow label={strings.stateSizeLabel} value={known(info.size, (size) => size.replace("x", " × "))} />
          <StateRow label={strings.stateDisplayHdrLabel} value={known(info.display_hdr, (on) => (on ? strings.valueOn : strings.valueOff))} />
          <StateRow label={strings.stateGainLabel} value={known(info.input_gain, (gain) => `× ${gain.toFixed(2)}`)} />
          <StateRow label={strings.paperWhiteLabel} value={`${status.paper_white} nits`} />
          <StateRow label={strings.statePeakLabel} value={known(info.peak, (peak) => `${Math.round(peak)} nits`)} />
        </>
      )}
    </>
  );
}
