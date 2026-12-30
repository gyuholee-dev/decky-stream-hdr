"""Talks to gamescope's X server to set or clear the HDR "look" LUT atom."""
from __future__ import annotations

import os
import pwd
import re
import shutil
import subprocess
from typing import Callable, Dict, List, Optional, Tuple

from . import reshade
from .errors import CodedError

ATOM = "GAMESCOPE_COLOR_LOOK_PQ"
# HDR visualization over the whole screen: ReShade effects that come with the plugin, run by gamescope's own ReShade.
# They are copied into the user's effect folder, which gamescope looks in before its own.
EFFECT_ATOM = "GAMESCOPE_RESHADE_EFFECT"
TECHNIQUE_ATOM = "GAMESCOPE_RESHADE_TECHNIQUE_IDX"
EFFECT_FOLDER = "streamhdr"  # ours, under both Shaders and Textures
ANALYSIS_EFFECT = EFFECT_FOLDER + "/lilium__hdr_analysis.fx"
HEATMAP_EFFECT = EFFECT_FOLDER + "/heatmaps.fx"
# adjust.fxh's settings when no color is adjusted.
NEUTRAL_VALUES = {"streamhdr_gain": 1.0, "streamhdr_slope": 1.0, "streamhdr_gamma": 1.0, "streamhdr_pivot": 26.0,
                  "streamhdr_peak": 1000.0, "streamhdr_saturation": 1.0}
# The effect and the technique number of each visualization.
EFFECTS = {
    "analysis": (ANALYSIS_EFFECT, 1),
    "heatmap": (HEATMAP_EFFECT, 0),
    "heatmap_extended": (HEATMAP_EFFECT, 1),
    "heatmap_classic": (HEATMAP_EFFECT, 2),
}
VISUALIZATIONS = ("off",) + tuple(EFFECTS)
SHADER_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "shaders")
ENVIRONMENT_FILE = "gamescope-environment"
# When nothing tells us where gamescope's X server is, use the display that gamescope sessions
# normally give it (other plugins that talk to gamescope rely on the same value).
FALLBACK_DISPLAY = ":1"
# CaptureHDR sets this to 1 on the root window of the first X server while its HDR screenshot viewer is shown. It
# is only read here: the screenshot already holds the color adjustment, and the look would apply it a second time.
VIEW_ATOM = "CAPTUREHDR_HDR_VIEW"
# gamescope's own account of the screen, on the same root window: the app whose picture is in front, and a
# (window, app id, pid) triple for every window that can be.
FOCUSED_APP_ATOM = "GAMESCOPE_FOCUSED_APP_GFX"
FOCUSABLE_ATOM = "GAMESCOPE_FOCUSABLE_WINDOWS"
STEAM_APP_ID = 769  # Steam's own interface
SCREEN_DISPLAY = ":0"


class GamescopeError(CodedError):
    """A problem the user can act on."""


def environment_file_for(uid: int, runtime_dir: Optional[str] = None) -> str:
    return os.path.join(runtime_dir or "/run/user/%d" % uid, ENVIRONMENT_FILE)


def parse_environment(text: str) -> Dict[str, str]:
    """Parse the KEY=VALUE lines of gamescope's environment file (it is sourced by a shell)."""
    result: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, separator, value = line.partition("=")
        if not separator or not key.isidentifier():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        result[key] = value
    return result


def read_environment(path: str) -> Dict[str, str]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            env = parse_environment(handle.read())
    except OSError:
        raise GamescopeError("env_missing", "gamescope's environment file was not found. Is gamescope running?")
    if "DISPLAY" not in env:
        raise GamescopeError("env_missing", "gamescope's environment file has no DISPLAY entry.")
    return env


def resolve_environment(path: str) -> "tuple[Dict[str, str], bool]":
    """Variables for reaching gamescope's X server, and whether they are only a best guess.

    The environment file that gamescope sessions write is preferred. Not every setup has it, so
    otherwise the DISPLAY we already have is used, and as a last resort the usual display.
    """
    try:
        return read_environment(path), False
    except GamescopeError:
        return {"DISPLAY": os.environ.get("DISPLAY") or FALLBACK_DISPLAY}, True


Runner = Callable[..., "subprocess.CompletedProcess[str]"]


def _run_xprop(args: list, env_file: str, run: Runner) -> str:
    variables, guessed = resolve_environment(env_file)
    env = dict(os.environ)
    env.update(variables)
    env["LC_ALL"] = "C"  # xprop's output is parsed, so it must not be translated
    try:
        result = run(["xprop", "-root"] + args, env=env, capture_output=True, text=True, timeout=10)
    except FileNotFoundError:
        raise GamescopeError("xprop_missing", "The xprop tool is not installed, so saturation cannot be applied.")
    except subprocess.TimeoutExpired:
        raise GamescopeError("xprop_timeout", "xprop timed out while talking to gamescope.")
    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        if guessed:
            # We could not find gamescope's display and the guess did not work either.
            raise GamescopeError("env_missing", "Could not reach gamescope's display (%s): %s" % (variables["DISPLAY"], detail), detail or None)
        raise GamescopeError("xprop_failed", "xprop failed: %s" % detail, detail or None)
    return result.stdout or ""


def set_look(lut_path: str, env_file: str, run: Runner = subprocess.run) -> None:
    _run_xprop(["-f", ATOM, "8s", "-set", ATOM, lut_path], env_file, run)


def clear_look(env_file: str, run: Runner = subprocess.run) -> None:
    _run_xprop(["-remove", ATOM], env_file, run)


def get_look(env_file: str, run: Runner = subprocess.run) -> Optional[str]:
    """Return the LUT path currently set on the atom, or None when it is not set."""
    output = _run_xprop([ATOM], env_file, run)
    match = re.search(r'=\s*"(.*)"', output)
    return match.group(1) if match else None


def _set_cardinal(atom: str, value: int, env_file: str, run: Runner) -> None:
    _run_xprop(["-f", atom, "32c", "-set", atom, str(value)], env_file, run)


def _effect_folders(home: Optional[str]) -> List[Tuple[str, str]]:
    """(folder in the plugin, folder of the user) for the files of our effects."""
    home = home or pwd.getpwuid(os.getuid()).pw_dir
    target = os.path.join(home, ".local", "share", "gamescope", "reshade")
    return [(os.path.join(SHADER_SOURCE, kind, EFFECT_FOLDER), os.path.join(target, kind, EFFECT_FOLDER))
            for kind in ("Shaders", "Textures")]


def install_effects(home: Optional[str] = None) -> None:
    try:
        for source, target in _effect_folders(home):
            shutil.copytree(source, target, dirs_exist_ok=True)
    except (OSError, shutil.Error) as exc:
        raise GamescopeError("effect_failed", "Could not copy the effects: %s" % exc, str(exc))


def remove_effects(home: Optional[str] = None) -> None:
    for _, target in _effect_folders(home):
        shutil.rmtree(target, ignore_errors=True)


def restore_preemptive_upscale(env_file: str, run: Runner = subprocess.run) -> None:
    """Turns pre-emptive upscaling back on. It stays off in gamescope when the effect goes away without us (the
    plugin was killed, or something else removed it), and without it a shrunk picture loses FSR's sharpening."""
    _set_preemptive_upscale(True, env_file, run)


def _set_preemptive_upscale(enabled: bool, env_file: str, run: Runner) -> None:
    """gamescope's pre-emptive upscaling (on by default) draws a picture ahead of time, and an effect is then
    applied twice: the color adjustment comes out stronger, the heatmaps lose their colors, and the analysis
    effect is compiled again for every other picture. It is turned off only while a visualization is shown."""
    variables, _ = resolve_environment(env_file)
    env = dict(os.environ)
    env.update(variables)
    env.pop("LD_LIBRARY_PATH", None)  # Decky's own libraries must not leak into a system tool
    command = ["gamescopectl", "upscale_preemptive", "true" if enabled else "false"]
    try:
        result = run(command, env=env, capture_output=True, text=True, timeout=10)
    except FileNotFoundError:
        raise GamescopeError("gamescopectl_missing", "The gamescopectl tool is not installed.")
    except subprocess.TimeoutExpired:
        raise GamescopeError("gamescopectl_timeout", "gamescopectl timed out while talking to gamescope.")
    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        raise GamescopeError("gamescopectl_failed", "gamescopectl failed: %s" % detail, detail or None)


def set_visualization(mode: str, env_file: str, run: Runner = subprocess.run,
                      values: Optional[Dict[str, float]] = None) -> None:
    """Shows the HDR visualization `mode`, or takes it off. `values` is the color adjustment (look.uniforms), which
    the effect does itself while it is shown; the color table must not be set then."""
    if mode in EFFECTS:
        _show_visualization(mode, values, env_file, run)
    else:
        if _our_effect(env_file, run) is not None:  # another's effect is left alone
            _run_xprop(["-remove", EFFECT_ATOM], env_file, run)
        _set_preemptive_upscale(True, env_file, run)


def clear_stale_visualization(env_file: str, run: Runner = subprocess.run) -> bool:
    """Takes off an effect of this plugin that a previous run left on the screen."""
    if _our_effect(env_file, run) is None:
        return False
    set_visualization("off", env_file, run)
    return True


def _our_effect(env_file: str, run: Runner) -> Optional[str]:
    match = re.search(r'=\s*"(%s/.*)"' % EFFECT_FOLDER, _run_xprop([EFFECT_ATOM], env_file, run))
    return match.group(1) if match else None


def _show_visualization(mode: str, values: Optional[Dict[str, float]], env_file: str, run: Runner) -> None:
    effect, technique = EFFECTS[mode]
    if _our_effect(env_file, run) != effect:  # not for every change of a color value
        install_effects()
    variables, _ = resolve_environment(env_file)
    try:  # before the effect, so that no frame has other values
        reshade.set_uniforms(reshade.socket_path(variables, os.path.dirname(env_file)),
                             dict(NEUTRAL_VALUES, **(values or {})))
    except OSError as exc:
        raise GamescopeError("effect_failed", "Could not set the effect's values: %s" % exc, str(exc))
    _set_cardinal(TECHNIQUE_ATOM, technique, env_file, run)
    _set_preemptive_upscale(False, env_file, run)
    _run_xprop(["-f", EFFECT_ATOM, "8u", "-set", EFFECT_ATOM, effect], env_file, run)  # also what makes it repaint


def watch_screen(env_file: str) -> "subprocess.Popen[bytes]":
    """An xprop that prints the properties that say what is on screen, now and on every change. The caller ends it."""
    env = dict(os.environ)
    env.update(resolve_environment(env_file)[0])
    env["DISPLAY"] = SCREEN_DISPLAY
    env["LC_ALL"] = "C"
    # -f creates the name on the X server: without it an xprop started before CaptureHDR first set the property
    # never reports it. The property itself is not written.
    command = ["xprop", "-root", "-f", VIEW_ATOM, "32c", "-spy", VIEW_ATOM, FOCUSED_APP_ATOM, FOCUSABLE_ATOM]
    return subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)


def parse_property(line: str) -> Tuple[str, List[int]]:
    """The name and numbers of a line printed by watch_screen. No numbers when the property is not set."""
    match = re.match(r"(\w+)(?:\(CARDINAL\) = ([\d, ]+))?", line)
    if not match:
        return "", []
    return match.group(1), [int(value) for value in (match.group(2) or "").replace(",", " ").split()]


def viewer_shown(screen: Dict[str, List[int]]) -> bool:
    return screen.get(VIEW_ATOM) == [1]


def other_app_in_front(screen: Dict[str, List[int]], stream_pid: Optional[int]) -> bool:
    """True when a game other than the stream is in front (Steam lets one be started over a running stream).
    The stream's app id is read from its own window. Unsure means False, and so does Steam's interface."""
    triples = screen.get(FOCUSABLE_ATOM, [])
    stream_apps = {triples[i + 1] for i in range(0, len(triples) - 2, 3) if triples[i + 2] == stream_pid}
    front = screen.get(FOCUSED_APP_ATOM) or [0]
    return bool(stream_apps) and front[0] not in stream_apps | {0, STEAM_APP_ID}


MODE_CONTROL_ATOM = "GAMESCOPE_XWAYLAND_MODE_CONTROL"
STREAM_SERVER = 1  # the X server the wrapper starts a stream on that is to be scaled up (see the template)


def screen_size(env_file: str, run: Runner = subprocess.run) -> Optional[Tuple[int, int]]:
    """The size of gamescope's X screen, which is the display's, or None when it cannot be read."""
    variables, _ = resolve_environment(env_file)
    env = dict(os.environ)
    env.update(variables)
    env["LC_ALL"] = "C"
    try:
        result = run(["xrandr", "--current"], env=env, capture_output=True, text=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"current (\d+) x (\d+)", result.stdout or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def set_game_resolution(width: int, height: int, env_file: str, run: Runner = subprocess.run) -> None:
    """Makes gamescope run the stream's X screen at this size and scale it to the display, with the scaling mode
    and filter of the quick menu. It is the property Steam's game resolution setting uses; gamescope undoes it
    when the game ends. The last number allows a size larger than the display, which is otherwise cut down to it."""
    _run_xprop(["-f", MODE_CONTROL_ATOM, "32c", "-set", MODE_CONTROL_ATOM, "%d, %d, %d, 1" % (STREAM_SERVER, width, height)], env_file, run)
