"""Filesystem locations used by the plugin. No dependency on the decky module."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional, Tuple

DATA_DIR_NAME = "decky-stream-hdr"
SHIM_NAME = "sdl_hdr_shim.so"
FLAG_NAME = "enabled"
PAPER_WHITE_NAME = "paper_white"
STREAM_EVENT_NAME = "stream_event"
HOST_GAMUT_NAME = "host_gamut"  # written by the injected library
TEMPLATE_NAME = "streaming_client.sh.tmpl"
# Where the streaming client writes its own log.
CLIENT_LOG = "/tmp/streaming_client.log"
LSFG_FLAG_NAME = "lsfg"
# For screenshots: while this file exists the panel is drawn in a demo state. Nothing else changes.
DEMO_NAME = "demo"
# While this file exists the plugin is in safe mode and does nothing (see safemode.py).
SAFE_MODE_NAME = "safe_mode"
# LSFG-VK, a frame generation Vulkan layer: where its manifest and configuration are looked for.
LSFG_MANIFEST_NAME = "VkLayer_LSFGVK_frame_generation.json"  # LSFG-VK 2
LSFG1_MANIFEST_NAME = "VkLayer_LS_frame_generation.json"  # LSFG-VK 1
LS_APP_ID = "993090"  # Lossless Scaling, which provides the DLL that LSFG-VK reads
LSFG_USER_MANIFEST_DIR = os.path.join(".local", "share", "vulkan", "implicit_layer.d")
LSFG_SYSTEM_MANIFEST_DIRS = ("/usr/share/vulkan/implicit_layer.d", "/etc/vulkan/implicit_layer.d")
# The Vulkan layers that Steam's runtime container offers to what runs in it, as that container sees them. Steam
# collects them when it starts: a layer installed later is not there until Steam is restarted.
STEAM_LAYER_DIR = "/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d"

# Where Steam keeps its files, in the order they are tried. The first is the usual place (SteamOS and
# most distributions); the others are links or older locations that point at the same folder.
STEAM_ROOT_CANDIDATES = (
    os.path.join(".local", "share", "Steam"),
    os.path.join(".steam", "steam"),
    os.path.join(".steam", "root"),
)


def find_streaming_client(home: str) -> str:
    """Path of Steam's streaming client: the first place it exists, else the usual place."""
    paths = [os.path.join(home, root, "steamrt64", "streaming_client") for root in STEAM_ROOT_CANDIDATES]
    return next((path for path in paths if os.path.isfile(path)), paths[0])


@dataclass(frozen=True)
class Paths:
    # Steam's streaming client and the copy of the original binary.
    client: str
    real: str
    # Plugin-owned files that must be visible inside the Steam runtime container,
    # so they live under the user's home instead of the plugin directory.
    data_dir: str
    shim: str
    flag: str
    paper_white: str
    stream_event: str
    host_gamut: str
    luts_dir: str
    # gamescope's environment file, which tells us how to reach its X server.
    gamescope_env: str
    # Files shipped inside the plugin package.
    shim_src: str
    template: str
    # Logs that tell what the running stream looks like.
    client_log: str
    console_log: str
    # Frame generation: our switch for it, and what shows that LSFG-VK is installed.
    lsfg_flag: str
    lsfg_manifests: Tuple[str, ...]  # LSFG-VK 2
    lsfg_manifests_v1: Tuple[str, ...]
    lsfg_config: str
    ls_dir: str  # where Steam puts Lossless Scaling by default
    ls_manifest: str  # Steam's record of that installation
    demo: str
    safe_mode: str
    steam_layer_dir: str = STEAM_LAYER_DIR  # see above
    proc_root: str = "/proc"
    drm_dir: str = "/sys/class/drm"  # where the display in use tells its peak brightness
    unix_sockets: str = "/proc/net/unix"
    # Set while the stream is to be scaled up, and by the wrapper when it then started it on the second X screen.
    upscale_flag: str = ""
    stream_screen: str = ""
    input_block: str = ""  # holds our PID while the stream is to get no input
    stream_white: str = ""  # the paper white the running stream started with (see controller.py)

    @staticmethod
    def for_user(home: str, plugin_dir: str, uid: Optional[int] = None) -> "Paths":
        client = find_streaming_client(home)
        data_dir = os.path.join(home, ".local", "share", DATA_DIR_NAME)
        uid = os.getuid() if uid is None else uid
        steam_root = os.path.dirname(os.path.dirname(client))  # the client sits in <Steam>/steamrt64/
        return Paths(
            client=client,
            real=client + ".real",
            data_dir=data_dir,
            shim=os.path.join(data_dir, SHIM_NAME),
            flag=os.path.join(data_dir, FLAG_NAME),
            paper_white=os.path.join(data_dir, PAPER_WHITE_NAME),
            stream_event=os.path.join(data_dir, STREAM_EVENT_NAME),
            host_gamut=os.path.join(data_dir, HOST_GAMUT_NAME),
            luts_dir=os.path.join(data_dir, "luts"),
            gamescope_env="/run/user/%d/gamescope-environment" % uid,
            shim_src=os.path.join(plugin_dir, "bin", SHIM_NAME),
            template=os.path.join(plugin_dir, "py_modules", "streamhdr", TEMPLATE_NAME),
            client_log=CLIENT_LOG,
            # the client sits in <Steam>/steamrt64/
            console_log=os.path.join(os.path.dirname(os.path.dirname(client)), "logs", "console-linux.txt"),
            lsfg_flag=os.path.join(data_dir, LSFG_FLAG_NAME),
            lsfg_manifests=tuple(
                os.path.join(folder, LSFG_MANIFEST_NAME)
                for folder in (os.path.join(home, LSFG_USER_MANIFEST_DIR),) + LSFG_SYSTEM_MANIFEST_DIRS
            ),
            lsfg_manifests_v1=tuple(
                os.path.join(folder, LSFG1_MANIFEST_NAME)
                for folder in (os.path.join(home, LSFG_USER_MANIFEST_DIR),) + LSFG_SYSTEM_MANIFEST_DIRS
            ),
            lsfg_config=os.path.join(home, ".config", "lsfg-vk", "conf.toml"),
            ls_dir=os.path.join(steam_root, "steamapps", "common", "Lossless Scaling"),
            ls_manifest=os.path.join(steam_root, "steamapps", "appmanifest_%s.acf" % LS_APP_ID),
            demo=os.path.join(data_dir, DEMO_NAME),
            upscale_flag=os.path.join(data_dir, "upscale"),
            stream_screen=os.path.join(data_dir, "stream_screen"),
            stream_white=os.path.join(data_dir, "stream_white"),
            input_block=os.path.join(data_dir, "input_block"),
            safe_mode=os.path.join(data_dir, SAFE_MODE_NAME),
        )
