// In-memory stand-in for the plugin backend, used only by the browser preview.
// It mirrors the replies of main.py so the panel can be styled without a device. The options
// (ranges, steps, defaults, what is frozen during a stream) come from the same file as the real backend.
import options from "streamhdr-options";

export interface PreviewStatus {
  hdr_enabled: boolean;
  hdr_active: boolean;
  plugin: "starting" | "ready" | "error";
  stream: "none" | "applied" | "missed";
  demo: boolean;
  safe: boolean;
  pending: boolean;
  missed_stream: boolean;
  lsfg_enabled: boolean;
  upscale_enabled: boolean;
  freeze_enabled: boolean;
  game?: { appid: string; name: string } | null;
  game_profile?: boolean;
  lsfg_available: boolean;
  lsfg_state: string;
  saturation: number;
  paper_white: number;
  contrast: number;
  gamma: number;
  streaming: boolean;
  wrapper: {
    client_found: boolean;
    wrapped: boolean;
    original_saved: boolean;
    shim_installed: boolean;
    enabled: boolean;
  };
  error: { code: string; detail: string | null } | null;
  look_error: { code: string; detail: string | null } | null;
  paper_white_error: { code: string; detail: string | null } | null;
}

export const knobs = {
  unreachable: false, // make every call fail, like a backend that did not load
  latencyMs: 150,
};

type OptionName = keyof typeof options;
const optionNames = Object.keys(options) as OptionName[];
const defaults = Object.fromEntries(optionNames.map((name) => [name, options[name].default])) as Pick<PreviewStatus, OptionName>;

const state: PreviewStatus = {
  ...defaults,
  hdr_active: false,
  plugin: "ready",
  stream: "none",
  demo: false,
  safe: false,
  pending: false,
  missed_stream: false,
  lsfg_available: true,
  lsfg_state: "ready",
  streaming: false,
  wrapper: {
    client_found: true,
    wrapped: true,
    original_saved: true,
    shim_installed: true,
    enabled: true,
  },
  error: null,
  look_error: null,
  paper_white_error: null,
};

// Per-game settings: only the color settings. While the streamed game has its own, the panel shows and changes
// those; the global ones stay as they were.
export const games = [
  { appid: "1", name: "Sample Game A: The Extraordinarily Long Adventure of the Lost Kingdom - Definitive Edition" },
  { appid: "2", name: "샘플 게임 B: 아주 긴 이름을 가진 잃어버린 왕국의 대모험 완전판 디럭스 에디션" },
];
const colorNames: OptionName[] = ["paper_white", "contrast", "gamma", "saturation"];
let gameIndex = 0;
const profiles = new Map<string, Record<string, number>>();

const profile = () => (state.streaming ? profiles.get(games[gameIndex].appid) : undefined);

export function selectGame(index: number) {
  gameIndex = index;
  patchState({});
}

const listeners = new Set<(status: PreviewStatus) => void>();

// Like the real backend's "status" event: sent when something changes that the panel did not ask for.
export function subscribe(listener: (status: PreviewStatus) => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function patchState(patch: Partial<PreviewStatus>) {
  Object.assign(state, patch);
  const status = handlers.get_status();
  listeners.forEach((listener) => listener(status));
}


// What the real backend does with a request: put it on the grid and inside the range.
const snap = (name: OptionName, value: number | boolean) => {
  const spec = options[name];
  if (typeof spec.default === "boolean") return Boolean(value);
  const { min, max, step } = spec as { min: number; max: number; step: number };
  return Math.max(min, Math.min(max, Math.round((Number(value) - min) / step) * step + min));
};

// The wrapper follows the HDR toggle, like the real backend installs and removes things.
const followToggle = () => {
  const on = state.hdr_enabled;
  state.wrapper = {
    ...state.wrapper,
    wrapped: on || state.wrapper.wrapped,
    original_saved: on || state.wrapper.original_saved,
    shim_installed: on || state.wrapper.shim_installed,
    enabled: on,
  };
};

const frozen = (name: OptionName) => state.streaming && Boolean((options[name] as { frozenWhileStreaming?: boolean }).frozenWhileStreaming);

const handlers: Record<string, (...args: any[]) => PreviewStatus> = {
  get_status: () => ({
    ...state,
    ...profile(),
    game: state.streaming ? games[gameIndex] : null,
    game_profile: profile() !== undefined,
    // The knobs below (streaming, pending, missed_stream, error) combine into the two states, as in the backend.
    plugin: state.safe ? "safe" : state.error ? "error" : state.pending ? "starting" : "ready",
    stream: state.streaming ? "applied" : state.missed_stream ? "missed" : "none",
    hdr_active: state.streaming && state.hdr_enabled,
    wrapper: { ...state.wrapper },
  }),
  set_option: (name: OptionName, value: number | boolean) => {
    if (optionNames.includes(name) && !frozen(name)) {
      const own = colorNames.includes(name) ? profile() : undefined;
      Object.assign(own ?? state, { [name]: snap(name, value) });
      if (name === "hdr_enabled") followToggle();
    }
    return handlers.get_status();
  },
  set_game_profile: (enabled: boolean) => {
    if (state.streaming) {
      const { appid } = games[gameIndex];
      if (!enabled) profiles.delete(appid);
      else if (!profiles.has(appid)) profiles.set(appid, Object.fromEntries(colorNames.map((name) => [name, state[name] as number])));
    }
    return handlers.get_status();
  },
  exit_safe_mode: () => {
    // Like the real thing: back to the normal state, by way of "starting" (shortened here).
    state.safe = false;
    state.pending = true;
    setTimeout(() => patchState({ pending: false }), 3000);
    return handlers.get_status();
  },
  reset_settings: () => {
    // Everything goes back to its default, except what is frozen during a stream.
    // With a game's own settings shown, only those go back to the defaults.
    const own = profile();
    if (own) for (const name of colorNames) own[name] = defaults[name] as number;
    else for (const name of optionNames) if (!frozen(name)) Object.assign(state, { [name]: defaults[name] });
    followToggle();
    return handlers.get_status();
  },
};

// The stream values are made up while a stream runs, so the rows can be styled.
let visualization = "off";
const streamInfo = () => ({
  visualization,
  host_gamut: state.streaming ? (state.hdr_enabled ? "BT.2020 HDR" : "BT.709 SDR") : null,
  colorspace: state.streaming ? (state.hdr_enabled ? "HDR10" : "sRGB") : null,
  codec: state.streaming ? "PyroWave" : null,
  size: state.streaming ? "1920x1200" : null,
  peak: state.streaming && state.hdr_enabled ? 735 : null,
});

export async function call(name: string, args: any[]): Promise<unknown> {
  await new Promise((resolve) => setTimeout(resolve, knobs.latencyMs));
  if (knobs.unreachable) throw new Error("backend unreachable (preview knob)");
  if (name === "get_stream_info") return streamInfo();
  if (name === "report_safe_toast") return undefined;
  if (name === "set_visualization") {
    visualization = args[0];
    return streamInfo();
  }
  const handler = handlers[name];
  if (!handler) throw new Error("unknown backend method: " + name);
  return handler(...args);
}
