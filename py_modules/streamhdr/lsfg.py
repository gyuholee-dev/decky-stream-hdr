"""Frame generation with LSFG-VK: is it going to work, and the plugin's profile for games that are not installed.

Two engines exist and both read a DLL that Lossless Scaling provides: LSFG-VK 1 (Decky LSFG-VK 0.12) uses
Lossless.dll, LSFG-VK 2 (0.15) uses lsfg-vk.dll. Both are only right in the "lsfg-vk" branch of Lossless Scaling.
With a DLL that does not fit, the engine ends the program that loaded it, and a stream then hangs the whole
system. So frame generation is only allowed when every condition is known to hold (see check), and the wrapper
looks once more at the files when a stream starts (see stamp).

LSFG-VK 2 lists the games installed on this device, so a game that is only installed on the host has no profile.
The plugin adds one profile of its own, PROFILE_NAME, for the streams of such games; its settings are changed in
LSFG-VK's own menu. The menu lists a profile that has one numeric id in active_in; ours carries LIST_ID, an id
in the range of non-Steam games, which belongs to no game here. Everything else in the file is left as it is.
LSFG-VK 1 keeps its own "current profile".
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import threading
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

from .paths import LS_APP_ID, Paths

PROFILE_NAME = "StreamHDR"
LIST_ID = "4058817317"

_VERSION = re.compile(r"^version\s*=\s*2\b", re.MULTILINE)
_TABLE = re.compile(r"^\s*\[")
_PROFILE_HEADER = re.compile(r"^\s*\[\[\s*profile\s*\]\]")
_OUR_NAME = re.compile(r"""^\s*name\s*=\s*(["'])%s\1\s*(#.*)?$""" % PROFILE_NAME)
_ACTIVE_IN = re.compile(r"^\s*active_in\s*=")


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return ""


def available(paths: Paths) -> bool:
    """True when LSFG-VK 2 is installed and has a version 2 configuration: the profile can be kept there."""
    return any(os.path.isfile(path) for path in paths.lsfg_manifests) and bool(_VERSION.search(_read(paths.lsfg_config)))


def _blocks(text: str) -> List[List[str]]:
    """The file split before every table header, so that a whole table can be found."""
    blocks: List[List[str]] = [[]]
    for line in text.splitlines():
        if _TABLE.match(line):
            blocks.append([])
        blocks[-1].append(line)
    return blocks


def _is_ours(block: List[str]) -> bool:
    return bool(block and _PROFILE_HEADER.match(block[0]) and any(_OUR_NAME.match(line) for line in block))


def _join(blocks: List[List[str]]) -> str:
    return "\n".join(line for block in blocks for line in block).rstrip() + "\n"


_WRITING = threading.Lock()


def _one_writer(function: Callable[[Paths], None]) -> Callable[[Paths], None]:
    """Status requests run side by side: two writers would cut each other's temporary file short."""
    @functools.wraps(function)
    def alone(paths: Paths) -> None:
        with _WRITING:
            function(paths)
    return alone


def _replace(path: str, text: str) -> None:
    target = os.path.realpath(path)  # a linked configuration stays a link
    tmp = target + ".streamhdr-tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, os.stat(target).st_mode & 0o777)
    os.replace(tmp, target)


@_one_writer
def ensure_profile(paths: Paths) -> None:
    """Adds our profile when it is not there. An existing one keeps the user's settings."""
    if not available(paths):
        return
    text = _read(paths.lsfg_config)
    blocks = _blocks(text)
    ours = next((block for block in blocks if _is_ours(block)), None)
    if ours is None:
        profile = '[[profile]]\nname = "%s"\nactive_in = ["%s"]\nmultiplier = 2\nflow_scale = 0.8\n' % (PROFILE_NAME, LIST_ID)
        _replace(paths.lsfg_config, text.rstrip() + "\n\n" + profile)
    elif not any(_ACTIVE_IN.match(line) for line in ours):
        ours.insert(1, 'active_in = ["%s"]' % LIST_ID)
        _replace(paths.lsfg_config, _join(blocks))


# -- is frame generation going to work ----------------------------------------------------------------------

READY = "ready"
LS_BRANCH = "lsfg-vk"
LS_INSTALLED = 4  # Steam's StateFlags of an installation that is complete and not being updated
# Steam adds this when the game is started in the "lsfg-vk" branch, which has no program to run. The files
# that frame generation reads are looked at on their own, so it says nothing against them.
LS_FILES_MISSING = 32
PROBE_SECONDS = 15
LAYER_NAMES = {"v1": "VK_LAYER_LS_frame_generation", "v2": "VK_LAYER_LSFGVK_frame_generation"}

_ANY_VERSION = re.compile(r"^version\s*=\s*(\d+)", re.MULTILINE)
_DLL = re.compile(r"""^\s*dll\s*=\s*(["'])(.*?)\1""", re.MULTILINE)
_CURRENT_PROFILE = re.compile(r"""^\s*current_profile\s*=\s*(["'])(.*?)\1""", re.MULTILINE)
_BETA_KEY = re.compile(r'"BetaKey"\s+"([^"]*)"')
_STATE_FLAGS = re.compile(r'"StateFlags"\s+"(\d+)"')


class Check(NamedTuple):
    reason: str  # READY, or why not: lsfg_missing, config_missing, engine_mismatch, ls_missing, ls_updating,
    # ls_branch, dll_missing, probe_failed, steam_restart
    kind: str = ""  # "v1" or "v2" once the engine is known
    stamp: Tuple[str, ...] = ()  # the state of the files it was decided on, one "path|size|mtime" each


Probe = Callable[[Paths, str, Tuple[str, ...]], Optional[bool]]


def _first(candidates: Tuple[str, ...]) -> str:
    return next((path for path in candidates if os.path.isfile(path)), "")


def _library_of(manifest: str) -> str:
    try:
        with open(manifest, "r", encoding="utf-8") as handle:
            library = json.load(handle)["layer"]["library_path"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return os.path.normpath(os.path.join(os.path.dirname(manifest), library))


def stamp_of(files: List[str]) -> Tuple[str, ...]:
    """What the wrapper compares at the start of a stream: path, size and modification time (seconds)."""
    lines = []
    for path in files:
        try:
            info = os.stat(path)
        except OSError:
            return ()
        lines.append("%s|%d|%d" % (path, info.st_size, int(info.st_mtime)))
    return tuple(lines)


def _ls_manifest_for(dll: str, default: str) -> str:
    """Steam's record of the installation the DLL belongs to (it may be in another library folder)."""
    game = os.path.dirname(dll)
    common = os.path.dirname(game)
    if os.path.basename(common) == "common" and os.path.basename(game):
        return os.path.join(os.path.dirname(common), "appmanifest_%s.acf" % LS_APP_ID)
    return default


def layer_listed(paths: Paths, name: str) -> Optional[bool]:
    """Whether the running Steam offers the layer to the streaming client. None: it cannot be told (Steam is not
    running, or does not run in a container that can be read)."""
    try:
        pids = [entry for entry in os.listdir(paths.proc_root) if entry.isdigit()]
    except OSError:
        return None
    entry = re.compile(r'"name"\s*:\s*"%s"' % re.escape(name))
    for pid in pids:
        process = os.path.join(paths.proc_root, pid)
        try:
            with open(os.path.join(process, "cmdline"), "rb") as handle:
                program = handle.read().split(b"\0", 1)[0]
        except OSError:
            continue
        if not program.endswith(b"/steamrt64/steam"):
            continue
        folder = os.path.join(process, "root", paths.steam_layer_dir.lstrip("/"))
        try:
            files = [os.path.join(folder, file) for file in os.listdir(folder) if file.endswith(".json")]
        except OSError:
            continue  # Steam's launcher, outside the container
        texts = [text for text in map(_read, files) if text]
        if texts:
            return any(entry.search(text) for text in texts)
    return None


def check(paths: Paths, probe: Optional[Probe] = None) -> Check:
    """Everything that has to hold for frame generation, in the order a user would fix it.

    Anything that is not clearly fine is a reason not to: the cost of a wrong yes is a frozen system."""
    v1 = _first(paths.lsfg_manifests_v1)
    v2 = _first(paths.lsfg_manifests)
    if not v1 and not v2:
        return Check("lsfg_missing")
    conf = _read(paths.lsfg_config)
    found = _ANY_VERSION.search(conf)
    version = int(found.group(1)) if found else 0
    kind = {1: "v1", 2: "v2"}.get(version, "")
    if not kind:
        return Check("config_missing")
    manifest = v2 if kind == "v2" else v1
    if not manifest:
        return Check("engine_mismatch", kind)  # the configuration of one version, the engine of the other
    library = _library_of(manifest)
    if not library or not os.path.isfile(library):
        return Check("lsfg_missing", kind)

    configured = _DLL.search(conf)
    dll = configured.group(2) if configured and configured.group(2) else ""
    if not dll:
        dll = os.path.join(paths.ls_dir, "lsfg-vk.dll" if kind == "v2" else "Lossless.dll")
    record = _read(_ls_manifest_for(dll, paths.ls_manifest))
    if not record:
        return Check("ls_missing" if not os.path.isfile(dll) else "ls_branch", kind)
    state = _STATE_FLAGS.search(record)
    if not state or int(state.group(1)) & ~LS_FILES_MISSING != LS_INSTALLED:
        return Check("ls_updating", kind)
    beta = _BETA_KEY.search(record)
    if not beta or beta.group(1) != LS_BRANCH:
        return Check("ls_branch", kind)
    if not os.path.isfile(dll):
        return Check("dll_missing", kind)

    stamp = stamp_of([library, dll])
    if not stamp:
        return Check("dll_missing", kind)
    if kind == "v1":
        profile = _CURRENT_PROFILE.search(conf)
        if not profile or not profile.group(2):
            return Check("config_missing", kind)
        if probe is not None and probe(paths, profile.group(2), stamp) is False:
            return Check("probe_failed", kind, stamp)
    if layer_listed(paths, LAYER_NAMES[kind]) is False:
        return Check("steam_restart", kind, stamp)
    return Check(READY, kind, stamp)


def run_probe(paths: Paths, profile: str, run=subprocess.run) -> Optional[bool]:
    """LSFG-VK 1 reads the DLL's shaders when a program starts and ends that program when they are missing.
    A short Vulkan program shows that without a stream being involved. None: it could not be tried."""
    tool = shutil.which("vulkaninfo", path=os.environ.get("PATH", "") + ":/usr/bin:/usr/local/bin")
    if tool is None:
        return None
    env = dict(os.environ)
    env.pop("LD_PRELOAD", None)
    if "LD_LIBRARY_PATH_ORIG" in env:  # Decky's own libraries must not leak into a system tool
        env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
    else:
        env.pop("LD_LIBRARY_PATH", None)
    env["HOME"] = os.path.dirname(os.path.dirname(os.path.dirname(paths.lsfg_config)))
    env.setdefault("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
    env["LSFG_PROCESS"] = profile
    try:
        result = run([tool, "--summary"], capture_output=True, text=True, timeout=PROBE_SECONDS, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        return None
    output = (result.stdout or "") + (result.stderr or "")
    if "extract the shaders" in output:
        return False
    if "Shaders extracted successfully" in output:
        return True
    return None


class Checker:
    """check() with the probe's answers remembered for as long as the files are the same."""

    def __init__(self, run=subprocess.run):
        self._run = run
        self._answers: Dict[Tuple[Tuple[str, ...], str], bool] = {}

    def _probe(self, paths: Paths, profile: str, stamp: Tuple[str, ...]) -> Optional[bool]:
        key = (stamp, profile)
        if key not in self._answers:
            answer = run_probe(paths, profile, self._run)
            if answer is None:
                return None
            self._answers[key] = answer
        return self._answers[key]

    def check(self, paths: Paths) -> Check:
        return check(paths, self._probe)
