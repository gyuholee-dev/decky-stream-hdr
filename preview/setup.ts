// Runs before the plugin code is loaded. Fakes the Steam setting the plugin reads its language from:
// open the preview with ?lang=en or ?lang=ko (the Steam names english and koreana work too) to pick the language;
// without it the browser's language is used.
const requested = new URLSearchParams(window.location.search).get("lang");
if (requested) {
  (window as any).LocalizationManager = { m_rgLocalesToUse: [requested] };
}
