import { setOverlayOpen } from "./api";

// Tells the backend when Steam's interface covers the stream, so that the controller stops reaching the host.
// Steam's composition state says how its interface is drawn over the game, whatever the screen: 0 not at all,
// 1 a notification, 4 the on-screen keyboard (which types into the stream). Anything else covers the stream.
const NOT_COVERING = [0, 1, 4];

// A select that closes in a Steam menu reports "not covering" for a moment (12 ms measured) although the menu stays
// open. A button still held would then reach the host, so the end of the covering counts only when it lasts.
const UNCOVER_DELAY_MS = 150;

// The state is a MobX observable, which MobX keeps under a symbol property of the store: it is subscribed to,
// so that nothing is read on a timer. Not a public interface: when it cannot be found, nothing is reported.
function compositionState() {
  const store = (window as any).SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.CompositionStateStore;
  if (!store) return null;
  const admin = Object.getOwnPropertySymbols(store)
    .map((key) => (store as any)[key])
    .find((value) => value?.values_);
  const value = admin?.values_.get("m_eLatestCompositionState");
  return value?.observe_ ? { store, value } : null;
}

// Steam repeats a direction that is held, until it is told that it was let go. During a stream that never comes once
// its interface has closed, and the repeating, with its sound, goes on: so it is ended here. The axis is cleared
// too, or Steam would take no other direction. Not a public interface either.
function stopRepeating() {
  try {
    for (const source of (window as any).FocusNavController?.m_rgGamepadInputSources ?? []) {
      const handler = source?.m_ButtonRepeatHandler;
      if (!handler?.Reset) continue;
      handler.Reset();
      handler.m_repeatOnAxis = 0;
    }
  } catch (error) {
    console.warn("StreamHDR: cannot stop Steam's button repeat", error);
  }
}

export function watchOverlayInput(): () => void {
  let open = false;
  let watched: ReturnType<typeof compositionState> = null;
  let unsubscribe: (() => void) | undefined;
  let uncovering: ReturnType<typeof setTimeout> | undefined;

  const uncover = () => {
    uncovering = undefined;
    void setOverlayOpen((open = false));
    stopRepeating();
  };
  const tell = () => {
    const state = watched?.store.m_eLatestCompositionState;
    const now = state !== undefined && !NOT_COVERING.includes(state);
    if (now) {
      clearTimeout(uncovering);
      uncovering = undefined;
      if (!open) void setOverlayOpen((open = true));
    } else if (open && uncovering === undefined) {
      uncovering = setTimeout(uncover, UNCOVER_DELAY_MS);
    }
  };
  // Steam may not have built the store yet when the plugin loads, and may build a new one: looked for again
  // whenever a game starts or ends or the focus moves.
  const attach = () => {
    try {
      const found = compositionState();
      if (found && found.value !== watched?.value) {
        unsubscribe?.();
        watched = found;
        unsubscribe = found.value.observe_(tell);
      }
      tell();
    } catch (error) {
      console.warn("StreamHDR: cannot watch Steam's interface", error);
    }
  };
  attach();
  const steam = (window as any).SteamClient;
  const registrations = [
    steam?.GameSessions?.RegisterForAppLifetimeNotifications?.(attach),
    steam?.System?.UI?.RegisterForFocusChangeEvents?.(attach),
  ];

  return () => {
    registrations.forEach((registration) => registration?.unregister?.());
    unsubscribe?.();
    clearTimeout(uncovering);
    if (open) void setOverlayOpen(false);
  };
}
