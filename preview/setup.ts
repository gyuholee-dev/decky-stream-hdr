// Runs before the plugin code is loaded. Fakes the Steam setting the plugin reads its language from:
// open the preview with ?lang=en, ko, ja, zh-CN or zh-TW (Steam names such as koreana work too) to pick the language;
// without it the browser's language is used.
const requested = new URLSearchParams(window.location.search).get("lang");
if (requested) {
  (window as any).LocalizationManager = { m_rgLocalesToUse: [requested] };
}
