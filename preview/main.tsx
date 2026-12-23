// Must be the first import: it fakes the Steam language setting before the plugin texts are resolved.
import "./setup";
import { useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";

import plugin from "../src/index";
import { strings } from "../src/strings";
import { games, knobs, patchState, selectGame } from "./backend";
import { router } from "./router";
import "./preview.css";
import "./mock_steam.css";

const errorCodes = Object.keys(strings.errors);

// The preview renders the same `content` element the plugin hands to Decky.
function Preview() {
  // Changing a knob remounts the panel so that it fetches the new state, like reopening it.
  const [remountKey, setRemountKey] = useState(0);
  const [unreachable, setUnreachable] = useState(knobs.unreachable);
  const [streaming, setStreaming] = useState(false);
  const [lsfg, setLsfg] = useState("ready");
  const [pending, setPending] = useState(false);
  const [missed, setMissed] = useState(false);
  const [demo, setDemo] = useState(false);
  const [safe, setSafe] = useState(false);
  const [error, setError] = useState("");
  const [saturationError, setSaturationError] = useState("");
  const [latency, setLatency] = useState(knobs.latencyMs);

  const remount = () => setRemountKey((key) => key + 1);
  const routePath = useSyncExternalStore(router.subscribe, router.currentPath);
  const RoutePage = useSyncExternalStore(router.subscribe, router.currentComponent);

  return (
    <div className="page">
      <div className="qam">
        <div className="qam-title">{plugin.titleView}</div>
        <div key={remountKey}>{plugin.content}</div>
      </div>

      {RoutePage && (
        <div className="page-window">
          <div className="page-window-bar">
            <button type="button" onClick={router.back}>
              Back
            </button>
            <span>{routePath}</span>
          </div>
          <div className="page-window-body">
            <RoutePage />
          </div>
        </div>
      )}

      <aside className="dev">
        <div className="note">
          Icon in the Decky plugin list: <span className="qam-icon">{plugin.icon}</span>
        </div>
        <h2>Preview controls</h2>
        <p className="note">
          These controls only exist in the browser preview. They change what the stand-in backend
          replies, so every panel state can be styled without a device.
        </p>
        <label>
          <input
            type="checkbox"
            checked={unreachable}
            onChange={(event) => {
              knobs.unreachable = event.target.checked;
              setUnreachable(event.target.checked);
              remount();
            }}
          />
          Backend unreachable
        </label>
        <label>
          <input
            type="checkbox"
            checked={streaming}
            onChange={(event) => {
              // Like a real stream starting: the panel is not reopened, it hears about it as an event.
              patchState({ streaming: event.target.checked });
              setStreaming(event.target.checked);
            }}
          />
          Streaming now
        </label>
        <label>
          Streamed game
          <select onChange={(event) => selectGame(Number(event.target.value))}>
            {games.map((game, index) => (
              <option key={game.appid} value={index}>
                {game.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Frame generation
          <select
            value={lsfg}
            onChange={(event) => {
              patchState({ lsfg_state: event.target.value, lsfg_available: event.target.value === "ready" });
              setLsfg(event.target.value);
              remount();
            }}
          >
            {["ready", "lsfg_missing", "config_missing", "engine_mismatch", "ls_missing", "ls_updating", "ls_branch", "dll_missing", "probe_failed", "steam_restart"].map((state) => (
              <option key={state} value={state}>
                {state}
              </option>
            ))}
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={pending}
            onChange={(event) => {
              patchState({ pending: event.target.checked });
              setPending(event.target.checked);
            }}
          />
          Not ready yet
        </label>
        <label>
          <input
            type="checkbox"
            checked={missed}
            onChange={(event) => {
              patchState({ missed_stream: event.target.checked });
              setMissed(event.target.checked);
            }}
          />
          Stream started without the plugin
        </label>
        <label>
          <input
            type="checkbox"
            checked={demo}
            onChange={(event) => {
              patchState({ demo: event.target.checked });
              setDemo(event.target.checked);
            }}
          />
          Demo mode (screenshots)
        </label>
        <label>
          <input
            type="checkbox"
            checked={safe}
            onChange={(event) => {
              patchState({ safe: event.target.checked });
              setSafe(event.target.checked);
              remount();
            }}
          />
          Safe mode
        </label>
        <label>
          HDR problem
          <select
            value={error}
            onChange={(event) => {
              patchState({ error: event.target.value ? { code: event.target.value, detail: "sample detail" } : null });
              setError(event.target.value);
              remount();
            }}
          >
            <option value="">none</option>
            {errorCodes.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </label>
        <label>
          Color adjustment problem
          <select
            value={saturationError}
            onChange={(event) => {
              patchState({ look_error: event.target.value ? { code: event.target.value, detail: "sample detail" } : null });
              setSaturationError(event.target.value);
              remount();
            }}
          >
            <option value="">none</option>
            {errorCodes.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </label>
        <label>
          Language
          {/* The texts are picked once, when the page loads, so a new choice reloads the page. */}
          <select
            value={new URLSearchParams(window.location.search).get("lang") ?? ""}
            onChange={(event) => {
              const url = new URL(window.location.href);
              if (event.target.value) url.searchParams.set("lang", event.target.value);
              else url.searchParams.delete("lang");
              window.location.href = url.toString();
            }}
          >
            <option value="">browser language</option>
            <option value="en">English</option>
            <option value="ko">한국어</option>
            <option value="ja">日本語</option>
            <option value="zh-CN">简体中文</option>
            <option value="zh-TW">繁體中文</option>
          </select>
        </label>
        <label>
          Backend latency: {latency} ms
          <input
            type="range"
            min={0}
            max={2000}
            step={50}
            value={latency}
            onChange={(event) => {
              knobs.latencyMs = Number(event.target.value);
              setLatency(Number(event.target.value));
            }}
          />
        </label>
        <button type="button" onClick={remount}>
          Reopen panel
        </button>
      </aside>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Preview />);
