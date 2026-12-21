"""A pretend LSFG-VK and Lossless Scaling installation, for the tests of frame generation."""
import os

V2_CONFIG = (
    'version = 2\n\n[global]\nallow_fp16 = true\n\n[[profile]]\nname = "A game"\nactive_in = ["1234"]\nmultiplier = 4\n'
)
V1_CONFIG = 'version = 1\n\n[global]\ncurrent_profile = "decky-lsfg-vk"\n\n[[game]]\nexe = "decky-lsfg-vk"\nmultiplier = 2\n'


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def build(paths, kind="v2", branch="lsfg-vk", flags="4", dll=True, manifest=True, config=None, dll_line=""):
    """Writes everything frame generation needs; the arguments take one piece away or change it."""
    v2 = kind == "v2"
    layer = (paths.lsfg_manifests if v2 else paths.lsfg_manifests_v1)[0]
    library = "liblsfg-vk-layer.so" if v2 else "liblsfg-vk.so"
    if manifest:
        _write(layer, '{"file_format_version": "1.0.0", "layer": {"library_path": "../../../lib/%s"}}' % library)
        _write(os.path.join(os.path.dirname(layer), "..", "..", "..", "lib", library), "library")
    _write(paths.lsfg_config, (config if config is not None else (V2_CONFIG if v2 else V1_CONFIG)) + dll_line)
    if branch is not None:
        _write(
            paths.ls_manifest,
            '"AppState"\n{\n\t"appid"\t\t"993090"\n\t"StateFlags"\t\t"%s"\n\t"UserConfig"\n\t{\n\t\t"BetaKey"\t\t"%s"\n\t}\n}\n'
            % (flags, branch),
        )
    if dll:
        _write(os.path.join(paths.ls_dir, "lsfg-vk.dll" if v2 else "Lossless.dll"), "dll-bytes")
    return layer
