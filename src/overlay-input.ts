import { setOverlayOpen } from "./api";

// Tells the backend when Steam's interface covers the stream, so that the controller stops reaching the host.
// Steam's composition state says how its interface is drawn over the game, whatever the screen: 0 not at all,
// 1 a notification, 4 the on-screen keyboard (which types into the stream). Anything else covers the stream.
const NOT_COVERING = [0, 1, 4];

export function watchOverlayInput(): () => void {
  let open = false;
  const timer = setInterval(() => {
    const main = (window as any).SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance;
    const state = main?.CompositionStateStore?.m_eLatestCompositionState;
    const now = state !== undefined && !NOT_COVERING.includes(state);
    if (now !== open) void setOverlayOpen((open = now));
  }, 100);
  return () => {
    clearInterval(timer);
    if (open) void setOverlayOpen(false);
  };
}
