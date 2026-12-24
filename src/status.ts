import { addEventListener, removeEventListener } from "@decky/api";
import { useEffect, useSyncExternalStore } from "react";

import { getStatus, Status } from "./api";

// The values a user changes in the panel. While a change of theirs is still on its way to the backend,
// an event must not put an older value back.
const USER_VALUES = ["hdr_enabled", "lsfg_enabled", "upscale_enabled", "freeze_enabled", "paper_white", "contrast", "gamma", "saturation", "game_profile"] as const;

// One store for every part of the panel. The backend holds the truth: it is read when a part appears or the
// panel is opened, and afterwards the backend sends an event whenever something changes on its own.
// Nothing asks the backend over and over.
interface Snapshot {
  status?: Status;
  failed: boolean;
}

let snapshot: Snapshot = { failed: false };
const subscribers = new Set<() => void>();
let latest = 0; // number of the newest change request
let pending = 0; // change requests that have not been answered yet

function publish(next: Partial<Snapshot>) {
  snapshot = { ...snapshot, ...next };
  subscribers.forEach((subscriber) => subscriber());
}

// A status that did not answer a change of the user's: it must not undo a change that is still on its way.
function receive(next: Status) {
  const previous = snapshot.status;
  if (!previous || pending === 0) return publish({ status: next, failed: false });
  const kept: Partial<Status> = {};
  for (const key of USER_VALUES) Object.assign(kept, { [key]: previous[key] });
  publish({ status: { ...next, ...kept }, failed: false });
}

export function refresh() {
  getStatus()
    .then(receive)
    .catch(() => publish({ failed: true }));
}

function subscribe(subscriber: () => void) {
  if (subscribers.size === 0) addEventListener<[Status]>("status", receive);
  subscribers.add(subscriber);
  return () => {
    subscribers.delete(subscriber);
    if (subscribers.size === 0) {
      removeEventListener("status", receive);
      snapshot = { failed: false }; // start afresh the next time the panel appears
    }
  };
}

// A reply that a newer change has overtaken is dropped, or a control would jump back to an old value
// while the user is still dragging it.
function send(request: Promise<Status>) {
  const id = ++latest;
  pending += 1;
  request
    .then((reply) => {
      if (id === latest) publish({ status: reply, failed: false });
    })
    .catch(() => publish({ failed: true }))
    .finally(() => {
      pending -= 1;
    });
}

// Shows a change at once, then sends it to the backend.
function change(patch: Partial<Status>, request: Promise<Status>) {
  if (snapshot.status) publish({ status: { ...snapshot.status, ...patch } });
  send(request);
}

export function useStatus() {
  const { status, failed } = useSyncExternalStore(subscribe, () => snapshot);
  useEffect(refresh, []);
  return { status, failed, send, change };
}
