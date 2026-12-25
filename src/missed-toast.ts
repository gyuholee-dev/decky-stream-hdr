import { addEventListener, removeEventListener, toaster } from "@decky/api";

import { getStatus, Status } from "./api";
import { strings } from "./strings";

// Tells the user once per stream, with a toast, that a stream started while the plugin was not ready and so
// runs without it. It is told at the moment the stream is found to be running without the plugin, even when
// the panel is closed. (Safe mode is not this: the plugin is off on purpose, and has its own toast.)
export function watchMissedStream(): () => void {
  let told = false;

  const follow = (status: Status) => {
    const missed = status.stream === "missed" && status.plugin !== "safe" && !status.demo && !status.desktop;
    if (!missed) {
      told = false;
      return;
    }
    if (told) return;
    told = true;
    toaster.toast({ title: strings.pluginName, body: strings.missedToast, duration: 8000 });
  };

  addEventListener<[Status]>("status", follow);
  getStatus()
    .then(follow)
    .catch(() => {}); // the panel reports a backend that cannot be reached
  return () => removeEventListener("status", follow);
}
