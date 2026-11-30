import type { PerformanceOverlay } from "./api";

// Steam's own Remote Play setting "Performance Overlay", reached through the store Steam's settings page
// uses. It is not part of Steam's public interface, so every step allows for it being gone or changed.
// Steam keeps the value itself: the plugin neither saves nor resets it.
interface ClientConfig {
  enable_performance_overlay(): boolean;
  enable_performance_icons(): boolean;
  set_enable_performance_overlay(value: boolean): void;
  set_enable_performance_icons(value: boolean): void;
}

interface RemotePlayStore {
  clientConfig: ClientConfig | undefined; // assigning sends the configuration to Steam
}

const store = () => (window as unknown as { RemotePlayStore_SteamUI?: RemotePlayStore }).RemotePlayStore_SteamUI;

// null when Steam does not offer the setting the way we know it.
export function readOverlay(): PerformanceOverlay | null {
  try {
    const config = store()?.clientConfig;
    if (!config) return null;
    if (config.enable_performance_overlay()) return "details";
    return config.enable_performance_icons() ? "icon" : "off";
  } catch {
    return null;
  }
}

// The same two switches Steam's settings page turns for each choice.
export function writeOverlay(level: PerformanceOverlay): void {
  try {
    const target = store();
    const config = target?.clientConfig;
    if (!target || !config) return;
    config.set_enable_performance_icons(level !== "off");
    config.set_enable_performance_overlay(level === "details");
    target.clientConfig = config;
  } catch (error) {
    console.error("StreamHDR: could not change the performance overlay", error);
  }
}
