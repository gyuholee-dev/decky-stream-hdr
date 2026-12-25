import { getStatus, setOverlayHotkey } from "./api";
import { findRemotePlay, hasHotkey, readHotkey, writeHotkey } from "./overlay-hotkey";

// Steam alone holds the Controller Overlay button, so the plugin keeps a copy with its own settings: a removed and
// restored plugin, or a config Steam has lost it from, gets the saved button back when the plugin starts. From then
// on the copy follows Steam, where the user may change it in the panel or on Steam's own page.
export function watchOverlayHotkey(): () => void {
  let stopped = false;
  let registration: { unregister: () => void } | undefined;

  getStatus()
    .then((status) => {
      const remotePlay = findRemotePlay();
      if (stopped || status.desktop || !remotePlay?.RegisterForSettingsChanges || !remotePlay.SetStreamingClientConfig) return;
      let saved = status.overlay_hotkey ?? "";
      let first = true;
      registration = remotePlay.RegisterForSettingsChanges((settings) => {
        const config = settings.RemotePlayClientConfig as unknown;
        if (Object.prototype.toString.call(config) !== "[object ArrayBuffer]") return;
        try {
          const bytes = config as ArrayBuffer;
          const current = hasHotkey(bytes) ? readHotkey(bytes) : "";
          const restore = first && saved !== "" && saved !== current;
          first = false;
          if (restore) remotePlay.SetStreamingClientConfig(writeHotkey(bytes, saved), settings.unStreamingSessionID);
          else if (current !== "" && current !== saved) void setOverlayHotkey((saved = current));
        } catch {
          // a config this plugin cannot read is left alone
        }
      });
    })
    .catch(() => {}); // the panel reports a backend that cannot be reached

  return () => {
    stopped = true;
    registration?.unregister();
  };
}
