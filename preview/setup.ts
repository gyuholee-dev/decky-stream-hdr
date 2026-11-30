// Runs before the plugin code is loaded. Fakes the Steam setting the plugin reads its language from:
// open the preview with ?lang=koreana (or ?lang=ko) to try another language.
const requested = new URLSearchParams(window.location.search).get("lang");
if (requested) {
  (window as any).LocalizationManager = { m_rgLocalesToUse: [requested] };
}

// Steam's Remote Play store, as far as the performance overlay setting uses it.
const overlay = { overlay: false, icons: false };
(window as any).RemotePlayStore_SteamUI = {
  clientConfig: {
    enable_performance_overlay: () => overlay.overlay,
    enable_performance_icons: () => overlay.icons,
    set_enable_performance_overlay: (value: boolean) => (overlay.overlay = value),
    set_enable_performance_icons: (value: boolean) => (overlay.icons = value),
  },
};
