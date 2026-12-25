import { Focusable, GamepadButton, ScrollPanelGroup, gamepadDialogClasses, scrollPanelClasses } from "@decky/ui";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";

// A page that scrolls with the gamepad. When the content is taller than the window, the window can take
// focus: moving the stick or d-pad first focuses the scrollbar (its thumb lights up), and then the stick
// or d-pad scrolls it. Steam's own scroll panel does the scrolling; this component makes the content
// focusable, shows a thin scrollbar and fills the space between Steam's top bar and bottom legend.
//
// The mechanism is the one other Decky plugins use for their info pages; the code is written for this project.
const CONTAINER_CLASS = "modal-position-container";
const BAR_WIDTH = "4px";

// Steam hides scrollbars by default. The thumb is dim until the window has focus, then it lights up.
const css = `
.${CONTAINER_CLASS} .${gamepadDialogClasses.ModalPosition} { top: 0; bottom: 0; padding: 0; }
.${CONTAINER_CLASS} .${scrollPanelClasses.ScrollPanel}::-webkit-scrollbar { display: initial !important; width: ${BAR_WIDTH}; }
.${CONTAINER_CLASS} .${scrollPanelClasses.ScrollPanel}::-webkit-scrollbar-thumb { border: 0; }
.${CONTAINER_CLASS} .${scrollPanelClasses.ScrollPanel}.gpfocuswithin::-webkit-scrollbar-thumb { background-color: currentColor; }
`;

export function ScrollWindow({ children, onCancel, endRef }: { children: ReactNode; onCancel?: (event: CustomEvent) => void; endRef?: RefObject<HTMLElement | null> }) {
  const panelRef = useRef<HTMLElement>(null);
  const [overflowing, setOverflowing] = useState(false);

  // The content is only a focus target when there is something to scroll.
  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (panel) setOverflowing(panel.scrollHeight > panel.clientHeight);
  }, [children]);

  // Steam hands out the focus when the page opens, before the content can take it, so nothing has it and the d-pad
  // does nothing. Take it as soon as the content is a focus target.
  useEffect(() => {
    if (overflowing) panelRef.current?.querySelector<HTMLElement>('[tabindex="0"]')?.focus({ preventScroll: true });
  }, [overflowing]);

  // The button in `endRef`, at the bottom of the content, takes the focus when it comes into view, and gives it back to the window
  // once it has left the view.
  const endButton = () => endRef?.current?.querySelector("button") ?? null;
  const shown = useRef(false);
  useEffect(() => {
    const panel = panelRef.current;
    const button = endButton();
    if (!panel || !button || !overflowing) return;
    const observer = new (panel.ownerDocument.defaultView ?? window).IntersectionObserver(
      ([entry]) => {
        if (entry.intersectionRatio >= 0.9) {
          shown.current = true;
          button.focus();
        } else if (!entry.isIntersecting) {
          shown.current = false;
          // The window is the nearest element around the button that can take focus. The position stays where the user scrolled to.
          if (button === panel.ownerDocument.activeElement) button.parentElement?.closest<HTMLElement>('[tabindex="0"]')?.focus({ preventScroll: true });
        }
      },
      { root: panel, threshold: [0, 0.9] },
    );
    observer.observe(button);
    return () => observer.disconnect();
  }, [overflowing]);

  // Gets the stick and d-pad input that the scroll panel had no use for, which is input past either end. Taking it here keeps
  // Steam from playing its "can't move" sound. With the button in view, moving down also gives it the focus again.
  const onPastEnd = (event: { detail: { button: GamepadButton } }) => {
    const { button } = event.detail;
    if (button === GamepadButton.DIR_DOWN && shown.current) endButton()?.focus();
    return [GamepadButton.DIR_UP, GamepadButton.DIR_DOWN, GamepadButton.DIR_LEFT, GamepadButton.DIR_RIGHT].includes(button);
  };

  const panel = (
    <ScrollPanelGroup {...({ ref: panelRef, focusable: false, style: { flex: 1, minHeight: 0 } } as object)}>
      <Focusable
        {...({ focusable: overflowing } as object)}
        noFocusRing
        onCancel={onCancel}
        actionDescriptionMap={overflowing ? { [GamepadButton.DIR_UP]: "Scroll Up", [GamepadButton.DIR_DOWN]: "Scroll Down" } : undefined}
      >
        {children}
      </Focusable>
    </ScrollPanelGroup>
  );

  return (
    // Steam publishes the heights of its top bar and bottom legend as variables.
    <div style={{ display: "flex", height: "-webkit-fill-available", margin: "var(--basicui-header-height, 40px) 0 var(--gamepadui-current-footer-height, 42px)" }}>
      <style>{css}</style>
      <div className={CONTAINER_CLASS} style={{ position: "relative", flex: 1 }}>
        {/* Steam's ModalPosition component draws nothing unless it is told to open a modal, so only its look is taken. */}
        <div className={`${gamepadDialogClasses.ModalPosition} ${gamepadDialogClasses.WithStandardPadding} Panel`}>
          <Focusable {...({ style: { display: "flex", flexDirection: "column", flex: 1, minHeight: 0, height: "100%" }, onGamepadDirection: onPastEnd } as object)}>
            {panel}
          </Focusable>
        </div>
      </div>
    </div>
  );
}
