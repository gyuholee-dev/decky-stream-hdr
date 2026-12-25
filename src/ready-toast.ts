import { addEventListener, removeEventListener, toaster } from "@decky/api";

import { getStatus, Status } from "./api";
import { screenReady } from "./safe-toast";
import { strings } from "./strings";

// Once per Steam start, tells the user with a toast that the plugin has become ready. The mark sits on the
// window, which outlives a reload of the plugin but not a restart of Steam, so reloading the plugin does not
// bring the toast back. (Safe mode and an error are not ready; they have their own messages.) It is never
// shown while a stream runs: a stream that started before the plugin was ready gets the "not applied" toast,
// and the "ready" one comes after that stream has ended.
const TOLD = "__streamhdrReadyToast";
// After a stream has ended, the toast waits this long (the stream's own end is still on the screen).
const AFTER_STREAM_MS = 2000;

// The plugin is ready when its wrapper is in place with the injected library and no error or safe mode is set.
function isReady(status: Status): boolean {
  return !status.desktop && status.plugin === "ready" && status.wrapper.wrapped && status.wrapper.shim_installed;
}

export function watchReady(): () => void {
  const store = window as any;
  let waiting = false;
  let stopped = false;
  // The wait for the screen starts when the plugin loads, not when a toast is due: by the time a stream has
  // ended it is long over, and the toast follows at once.
  const screen = screenReady();
  let streamEnded = 0; // when the last stream was seen to end (0: none yet)
  let streaming = false;

  const tell = async () => {
    waiting = true;
    await screen;
    // The toast comes at least AFTER_STREAM_MS after the end of a stream: at once when that much time has
    // already passed (a stream that ended while the plugin was still starting), else after what is left.
    const left = streamEnded + AFTER_STREAM_MS - Date.now();
    if (streamEnded && left > 0) await new Promise((resolve) => setTimeout(resolve, left));
    waiting = false;
    if (stopped || store[TOLD]) return;
    // The state may have changed while waiting: ask again, and tell only if the plugin is in place right now.
    const latest = await getStatus().catch(() => null);
    if (stopped || store[TOLD] || !latest) return;
    // A stream is running, or the plugin is not ready after all: the next status event starts over.
    if (latest.stream !== "none" || !isReady(latest)) return;
    store[TOLD] = true;
    toaster.toast({ title: strings.pluginName, body: strings.readyToast, duration: 5000 });
  };
  const follow = (status: Status) => {
    if (status.stream !== "none") streaming = true;
    else if (streaming) {
      streaming = false;
      streamEnded = Date.now();
    }
    // While a stream runs nothing is shown. A stream that started before the plugin was ready has its own
    // toast; this one follows when that stream has ended and the plugin is ready.
    if (store[TOLD] || waiting || status.demo || status.stream !== "none" || !isReady(status)) return;
    void tell();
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
