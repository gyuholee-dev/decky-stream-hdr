import { addEventListener, removeEventListener, toaster } from "@decky/api";

import { getStatus, reportSafeToast, Status } from "./api";
import { strings } from "./strings";

// Right after a boot the plugin's screen code runs before anything can be seen, and a toast shown then is
// lost. Steam says when its services are up; the screen appears a little after that. Where there is no such
// signal (or it does not come), only a longer wait is left.
const AFTER_READY_MS = 5000;
const WITHOUT_SIGNAL_MS = 20000;
const SIGNAL_LIMIT_MS = 60000;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export async function screenReady(): Promise<"signal" | "delay"> {
  const app = (window as any).App;
  if (typeof app?.WaitForServicesInitialized === "function") {
    try {
      const came = await Promise.race([
        Promise.resolve(app.WaitForServicesInitialized()).then(() => true),
        sleep(SIGNAL_LIMIT_MS).then(() => false),
      ]);
      if (came) {
        await sleep(AFTER_READY_MS);
        return "signal";
      }
    } catch {
      // Fall through to the plain wait.
    }
  }
  await sleep(WITHOUT_SIGNAL_MS);
  return "delay";
}

// Tells the user once, with a toast, that the plugin is in safe mode. It may already be when the plugin's
// screen code loads (Steam has just started), or turn so a moment later, while the key is still being held.
export function watchSafeMode(): () => void {
  const started = Date.now();
  let safe = false;
  let told = false;
  let waiting = false;
  let stopped = false;

  const tell = async () => {
    waiting = true;
    const how = await screenReady();
    waiting = false;
    if (stopped || !safe) return;
    told = true;
    toaster.toast({ title: strings.pluginName, body: strings.safeToast, duration: 8000 });
    // Written to the plugin's log, to see which way was taken and how long it took.
    reportSafeToast(how, Math.round((Date.now() - started) / 1000)).catch(() => {});
  };
  const follow = (status: Status) => {
    safe = status.plugin === "safe" && !status.desktop;
    if (!safe) told = false;
    else if (!told && !waiting) void tell();
  };

  addEventListener<[Status]>("status", follow);
  getStatus()
    .then(follow)
    .catch(() => {}); // the panel reports a backend that cannot be reached
  return () => {
    stopped = true;
    removeEventListener("status", follow);
  };
}
