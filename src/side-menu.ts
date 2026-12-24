import { callable } from "@decky/api";

// Tells the backend when the Steam menu or the Quick Access Menu is opened or closed, so that it can freeze the
// stream behind it. Uses objects inside Steam's interface, so a Steam update can break it.
const setMenuOpen = callable<[open: boolean], void>("set_menu_open");
const mainWindow = () => (window as any).SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance;

export function watchSideMenu() {
  let watched: unknown = null;
  let stop: (() => void) | undefined;

  // The objects may not exist yet when the plugin loads, so this is called again when games and focus change.
  const attach = () => {
    const menus = mainWindow()?.MenuStore;
    if (!menus) return;
    const admin = Object.getOwnPropertySymbols(menus)
      .map((key) => (menus as any)[key])
      .find((value) => value?.values_);
    const menu = admin?.values_.get("m_eOpenSideMenu");
    if (!menu?.observe_ || menu === watched) return;
    stop?.();
    watched = menu;
    let open = !!menus.m_eOpenSideMenu; // 0: none, anything else: the menu or the Quick Access Menu
    void setMenuOpen(open);
    stop = menu.observe_(() => {
      const now = !!menus.m_eOpenSideMenu;
      if (now !== open) void setMenuOpen((open = now));
    });
  };

  attach();
  const client = (window as any).SteamClient;
  const games = client?.GameSessions?.RegisterForAppLifetimeNotifications?.(attach);
  const focus = client?.System?.UI?.RegisterForFocusChangeEvents?.(attach);
  return () => {
    stop?.();
    games?.unregister();
    focus?.unregister();
    void setMenuOpen(false); // nobody is left to say that the menu closed
  };
}
