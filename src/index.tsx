import { ButtonItem, ConfirmModal, Field, gamepadDialogClasses, gamepadSliderClasses, Navigation, PanelSection, PanelSectionRow, showModal, useQuickAccessVisible } from "@decky/ui";
import { definePlugin, routerHook } from "@decky/api";
import { useEffect, useRef } from "react";

import { AnalysisTools } from "./analysis-tools";
import { GroupHeader, usePersistentOpen } from "./collapsible";
import { exitSafeMode, resetSettings, Status } from "./api";
import { GameProfile } from "./game-profile";
import { TitleView } from "./header";
import { InfoIcon, StreamIcon } from "./icon";
import { infoRoute, InfoPage } from "./info-page";
import { KeepAll } from "./keep-all";
import { Notice, NoticeTone } from "./notice";
import { FieldContext, OptionSlider, OptionToggle } from "./option-fields";
import { OverlayHotkey } from "./overlay-hotkey-field";
import { watchOverlayInput } from "./overlay-input";
import { watchOverlayHotkey } from "./overlay-keep";
import { watchMissedStream } from "./missed-toast";
import { watchReady } from "./ready-toast";
import { watchSafeMode } from "./safe-toast";
import { refresh, useStatus } from "./status";
import { ErrorInfo, errorText, strings } from "./strings";
import { NoticeKind, panelView } from "./view";

// Steam scrolls a focused row into view only until its top edge shows, which leaves the last rows half
// hidden behind the bottom bar. Keeping this much space clear below a focused row fixes that.
const SCROLL_PADDING = "16px";

// The "Plugin Info" row at the bottom of the panel: a small line of text with an icon that opens the
// info page (the repository link is on that page). It is a plain row, not a full-size button, and is
// only highlighted when it has focus.
function Footer({ onRequest, frozen, reset = true }: { onRequest: (request: Promise<Status>) => void; frozen: boolean; reset?: boolean }) {
  const confirmReset = () =>
    showModal(
      <ConfirmModal
        strTitle={strings.resetTitle}
        strDescription={<KeepAll>{strings.resetDescription}</KeepAll>}
        strOKButtonText={strings.resetConfirmButton}
        strCancelButtonText={strings.cancelButton}
        onOK={() => onRequest(resetSettings())}
      />,
    );

  return (
    <>
      <PanelSectionRow>
        {/* A row's highlight reaches both edges of the panel; this keeps it to the width of the buttons. */}
        <div style={{ margin: "0 16px" }}>
          <Field
            focusable={!frozen}
            bottomSeparator="none"
            onActivate={frozen ? undefined : () => Navigation.Navigate(infoRoute)}
            onClick={frozen ? undefined : () => Navigation.Navigate(infoRoute)}
            description={
              <span style={{ display: "flex", justifyContent: "center", alignItems: "center", fontSize: "12px", opacity: frozen ? 0.4 : 1 }}>
                <span style={{ display: "inline-flex", marginRight: "5px" }}>
                  <InfoIcon />
                </span>
                {strings.infoButton}
              </span>
            }
          />
        </div>
      </PanelSectionRow>
      {reset && (
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={frozen} onClick={confirmReset}>
            {strings.resetButton}
          </ButtonItem>
        </PanelSectionRow>
      )}
    </>
  );
}

// The one control of safe mode: ending it, after a confirmation.
function SafeExit({ onRequest }: { onRequest: (request: Promise<Status>) => void }) {
  const confirm = () =>
    showModal(
      <ConfirmModal
        strTitle={strings.safeExitButton}
        strDescription={<KeepAll>{strings.safeExitDescription}</KeepAll>}
        strOKButtonText={strings.safeExitConfirmButton}
        strCancelButtonText={strings.cancelButton}
        onOK={() => onRequest(exitSafeMode())}
      />,
    );

  return (
    <PanelSectionRow>
      <ButtonItem layout="below" onClick={confirm}>
        {strings.safeExitButton}
      </ButtonItem>
    </PanelSectionRow>
  );
}

// The color sliders in a section of their own, closed until the user opens it (like the analysis tools).
function ColorAdjustment({ field, locked }: { field: FieldContext; locked: boolean }) {
  const [wanted, toggle] = usePersistentOpen("streamhdr.color.open");
  const open = wanted && !locked; // shown closed while the panel is locked
  return (
    <>
      <GroupHeader title={strings.colorAdjustTitle} open={open} disabled={locked} onToggle={toggle} />
      {open && (
        <>
          {field.view.lockStreamFrozen && <GameProfile {...field} />}
          <OptionSlider {...field} name="paper_white" suffix=" nits" label={strings.paperWhiteLabel} description={strings.paperWhiteDescription} />
          <OptionSlider {...field} name="contrast" suffix="%" label={strings.contrastLabel} description={strings.contrastDescription} />
          <OptionSlider {...field} name="gamma" label={strings.gammaLabel} description={strings.gammaDescription} />
          <OptionSlider {...field} name="saturation" suffix="%" label={strings.saturationLabel} description={strings.saturationDescription} />
        </>
      )}
    </>
  );
}

function Message({ text, tone }: { text: string; tone: NoticeTone }) {
  return (
    <PanelSection>
      <PanelSectionRow>
        <Notice tone={tone}>{text}</Notice>
      </PanelSectionRow>
    </PanelSection>
  );
}

// Why frame generation cannot be used, in words (the state comes from the backend, see lsfg.py).
function lsfgReason(texts: typeof strings, state: string): string {
  const reasons: Record<string, string> = {
    lsfg_missing: texts.lsfgReasonLsfgMissing,
    config_missing: texts.lsfgReasonConfigMissing,
    engine_mismatch: texts.lsfgReasonEngineMismatch,
    ls_missing: texts.lsfgReasonLsMissing,
    ls_updating: texts.lsfgReasonLsUpdating,
    ls_branch: texts.lsfgReasonLsBranch,
    dll_missing: texts.lsfgReasonDllMissing,
    probe_failed: texts.lsfgReasonProbeFailed,
    steam_restart: texts.lsfgReasonSteamRestart,
  };
  return reasons[state] ?? texts.lsfgUnavailableDescription;
}

function Panel() {
  const { status, failed, send, change } = useStatus();
  // Opening the panel again reads the status again: that is also when a stream without the plugin is looked for.
  const visible = useQuickAccessVisible();
  useEffect(() => {
    if (visible) refresh();
  }, [visible]);

  if (failed) return <Message tone="error" text={strings.statusUnavailable} />;
  if (!status) return <Message tone="info" text={strings.statusLoading} />;

  if (status.desktop) return <Message tone="info" text={strings.desktopNotice} />;

  const view = panelView(status.plugin, status.stream, status.demo);
  const field = { status, view, change };
  const notices: Record<NoticeKind, string> = {
    starting: strings.pendingNotice,
    missedStarting: strings.missedPendingNotice,
    missedReady: strings.missedReadyNotice,
    streaming: strings.streamingNotice,
    safe: strings.safeNotice,
  };
  // Problems come first, right under the header, each in its own red box; below them a blue box says why
  // something is locked. The safe mode notice is red too: the plugin is not doing its work.
  const problems = view.demo ? [] : [status.error, status.paper_white_error, status.look_error].filter((error): error is ErrorInfo => error !== null);

  const boxes = (
    <>
      {problems.map((error, index) => (
        <PanelSectionRow key={index}>
          <Notice tone="error">{errorText(error)}</Notice>
        </PanelSectionRow>
      ))}
      {view.notice && (
        <PanelSectionRow>
          <Notice tone={view.safe ? "error" : "info"}>{notices[view.notice]}</Notice>
        </PanelSectionRow>
      )}
    </>
  );

  if (view.safe)
    return (
      <PanelSection>
        {boxes}
        <SafeExit onRequest={send} />
        <Footer onRequest={send} frozen={false} reset={false} />
      </PanelSection>
    );

  return (
    <>
      <PanelSection>
        {boxes}
        <OptionToggle {...field} name="hdr_enabled" label={strings.hdrToggleLabel} description={strings.hdrToggleDescription} />
        <OptionToggle {...field} name="upscale_enabled" label={strings.upscaleToggleLabel} description={strings.upscaleToggleDescription} />
        {/* In the demo state frame generation is shown too, drawn as on and available. */}
        <OptionToggle
          {...field}
          name="lsfg_enabled"
          label={strings.lsfgToggleLabel}
          description={status.lsfg_available || view.demo ? strings.lsfgToggleDescription : lsfgReason(strings, status.lsfg_state)}
          unavailable={!status.lsfg_available && !view.demo}
        />
        <OverlayHotkey locked={view.lockAll || view.lockStreamFrozen} />
        <ColorAdjustment field={field} locked={view.lockAll} />
        <AnalysisTools status={status} view={view} />
        <Footer onRequest={send} frozen={view.lockAll} />
      </PanelSection>
    </>
  );
}

// A slider's value ("280 nits") is never cut short with "...": its column keeps the width of its text, and the
// label beside it gives way instead. Steam's class names are looked up by their names, as the hashes change.
// (DescriptionValueText, the element that carries the "...", is missing from the library's type.)
const sliderClasses = gamepadSliderClasses as Record<string, string> | undefined;
const KEEP_SLIDER_VALUE = [sliderClasses?.DescriptionValue, sliderClasses?.DescriptionValueText]
  .filter(Boolean)
  .map((name) => `.streamhdr-marker + * .${name} { min-width: max-content !important; flex-shrink: 0 !important; }`)
  .join(" ");

// Every label and value in the panel stays on one line. Only explanations wrap (see KeepAll). Steam's own class
// for a row's label is named too, in case it sets how it wraps itself.
const fieldClasses = gamepadDialogClasses as Record<string, string> | undefined;
const NO_WRAP = [".streamhdr-marker + *", fieldClasses?.FieldLabel && `.streamhdr-marker + * .${fieldClasses.FieldLabel}`]
  .filter(Boolean)
  .join(", ");

// Sets the scroll padding on the panel's scrolling container while the panel is shown.
function ScrollPadding() {
  const marker = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    let element: HTMLElement | null = marker.current?.parentElement ?? null;
    while (element && !/(auto|scroll)/.test(getComputedStyle(element).overflowY)) element = element.parentElement;
    if (!element) return;
    const scroller = element;
    const previous = scroller.style.scrollPaddingBottom;
    scroller.style.scrollPaddingBottom = SCROLL_PADDING;
    return () => {
      scroller.style.scrollPaddingBottom = previous;
    };
  }, []);
  // Steam leaves 24px under every panel section and draws a line under its last row. Here the panel ends 16px
  // under the last button instead: the row already has 10px of padding, and 6px more goes on the section.
  return (
    <>
      <style>
        {/* The section's own bottom margin, and the line Steam draws under its last row. */
        ".streamhdr-marker + * { margin-bottom: 0 !important; padding-bottom: 6px !important; } .streamhdr-marker + * > :last-child > :last-child::after { display: none !important; }"}
      </style>
      <style>{KEEP_SLIDER_VALUE}</style>
      <style>{`${NO_WRAP} { white-space: nowrap; }`}</style>
      <span ref={marker} className="streamhdr-marker" style={{ display: "none" }} />
    </>
  );
}

function Content() {
  return (
    <>
      <ScrollPadding />
      <Panel />
    </>
  );
}

export default definePlugin(() => {
  routerHook.addRoute(infoRoute, () => <InfoPage />, { exact: true });
  const stopWatchingSafeMode = watchSafeMode();
  const stopWatchingMissedStream = watchMissedStream();
  const stopWatchingReady = watchReady();
  const stopWatchingOverlayHotkey = watchOverlayHotkey();
  const stopWatchingOverlayInput = watchOverlayInput();

  return {
    name: strings.pluginName,
    titleView: <TitleView />,
    content: <Content />,
    icon: <StreamIcon />,
    onDismount() {
      routerHook.removeRoute(infoRoute);
      stopWatchingSafeMode();
      stopWatchingMissedStream();
      stopWatchingReady();
      stopWatchingOverlayHotkey();
      stopWatchingOverlayInput();
    },
  };
});
