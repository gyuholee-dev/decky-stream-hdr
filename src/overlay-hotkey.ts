import { useEffect, useState } from "react";

// The button that opens Steam's streaming menu while a stream is running (Steam's "Controller Overlay" setting
// under Remote Play). Steam hides that setting in Game Mode, and with the Legion Go 2's always-present virtual
// keyboard its default ends up as the Esc key, which cannot be pressed. So this reads and writes the same field
// of Steam's Remote Play client config that Steam's own settings page does.

// Field 16 of Steam's client config, a string: "auto", "start", "back", "guide", "y" or "none".
const HOTKEY_FIELD = 16;
export const DEFAULT_HOTKEY = "auto";

interface Settings {
  RemotePlayClientConfig: ArrayBuffer;
  unStreamingSessionID: number;
}

// The config is a protocol buffer message. Only that one field is touched: every other field is copied as it is,
// so fields this plugin does not know about are kept.
interface Field {
  number: number;
  bytes: Uint8Array; // the whole field: tag and value
  value: Uint8Array; // the value of a text field (empty for other wire types)
}

function readVarint(data: Uint8Array, start: number): [number, number] {
  let result = 0;
  let shift = 0;
  let at = start;
  for (;;) {
    if (at >= data.length || shift > 63) throw new Error("bad varint"); // up to 10 bytes: a negative number takes all of them
    const byte = data[at++];
    result += (byte & 0x7f) * 2 ** shift;
    if (!(byte & 0x80)) return [result, at];
    shift += 7;
  }
}

function parseFields(data: Uint8Array): Field[] {
  const fields: Field[] = [];
  let at = 0;
  while (at < data.length) {
    const start = at;
    const [tag, afterTag] = readVarint(data, at);
    const type = tag & 7;
    let end = afterTag;
    let value: Uint8Array = new Uint8Array(0);
    if (type === 0) {
      end = readVarint(data, afterTag)[1];
    } else if (type === 1) {
      end = afterTag + 8;
    } else if (type === 2) {
      const [length, afterLength] = readVarint(data, afterTag);
      end = afterLength + length;
      value = data.subarray(afterLength, end);
    } else if (type === 5) {
      end = afterTag + 4;
    } else {
      throw new Error("unsupported wire type");
    }
    if (end > data.length) throw new Error("truncated field");
    fields.push({ number: Math.floor(tag / 8), bytes: data.subarray(start, end), value });
    at = end;
  }
  return fields;
}

export function hasHotkey(config: ArrayBuffer): boolean {
  return parseFields(new Uint8Array(config)).some((entry) => entry.number === HOTKEY_FIELD);
}

export function readHotkey(config: ArrayBuffer): string {
  const field = parseFields(new Uint8Array(config)).find((entry) => entry.number === HOTKEY_FIELD);
  return field ? new TextDecoder().decode(field.value) : DEFAULT_HOTKEY;
}

// The config with the hotkey field set, as the base64 text Steam takes.
export function writeHotkey(config: ArrayBuffer, hotkey: string): string {
  const kept = parseFields(new Uint8Array(config)).filter((entry) => entry.number !== HOTKEY_FIELD);
  const text = new TextEncoder().encode(hotkey);
  // The tag (field 16, length-delimited = 130) is a two-byte varint; the texts are short, so one length byte.
  const added = new Uint8Array([0x82, 0x01, text.length, ...text]);
  const out = new Uint8Array(kept.reduce((sum, entry) => sum + entry.bytes.length, 0) + added.length);
  let at = 0;
  for (const entry of kept) {
    out.set(entry.bytes, at);
    at += entry.bytes.length;
  }
  out.set(added, at);
  let binary = "";
  for (const byte of out) binary += String.fromCharCode(byte);
  return btoa(binary);
}

// The hotkey now set in Steam (null until Steam has reported it), and a way to change it. Steam reports its settings again when they change, also when the user changes the same
// setting on Steam's own page.
// The quick access panel's own SteamClient has no RemotePlay; the page that opened it (Steam's main page) does.
export function findRemotePlay() {
  const own = typeof SteamClient === "undefined" ? undefined : SteamClient.RemotePlay;
  return own ?? (window.opener as Window | null)?.SteamClient?.RemotePlay;
}

export function useOverlayHotkey(): { hotkey: string | null; setHotkey: (hotkey: string) => void } {
  const [hotkey, setShown] = useState<string | null>(null);
  const [latest, setLatest] = useState<Settings | null>(null);

  useEffect(() => {
    const remotePlay = findRemotePlay();
    if (!remotePlay?.RegisterForSettingsChanges || !remotePlay.SetStreamingClientConfig) return;
    const registration = remotePlay.RegisterForSettingsChanges((settings) => {
      // Not `instanceof`: the settings come from another page of Steam, whose ArrayBuffer is not this one.
      const config = settings.RemotePlayClientConfig as unknown;
      if (Object.prototype.toString.call(config) !== "[object ArrayBuffer]") return;
      try {
        setShown(readHotkey(config as ArrayBuffer));
        setLatest({ RemotePlayClientConfig: config as ArrayBuffer, unStreamingSessionID: settings.unStreamingSessionID });
      } catch {
        setShown(null); // a config this plugin cannot read is left alone
      }
    });
    return () => registration?.unregister();
  }, []);

  const setHotkey = (value: string) => {
    const remotePlay = findRemotePlay();
    if (!latest || !remotePlay) return;
    remotePlay.SetStreamingClientConfig(writeHotkey(latest.RemotePlayClientConfig, value), latest.unStreamingSessionID);
    setShown(value);
  };
  return { hotkey, setHotkey };
}
