"""Small JSON settings store that tolerates a missing or damaged file."""
from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, Optional

from .options import DEFAULTS, from_display_gamma, from_percent, is_valid, snap

# The options a game can have values of its own for: the color adjustment.
GAME_OPTIONS = ("paper_white", "contrast", "gamma", "saturation")
# Up to 1.3.10 "contrast" and "saturation" were percentages and "gamma" a display gamma in hundredths, so the 0 to
# 100 values are saved under keys of their own.
SAVED_KEYS = {"contrast": "contrast_level", "gamma": "gamma_level", "saturation": "saturation_level"}
# Steam's Controller Overlay buttons; the chosen one is kept here too, and no reset takes it away.
OVERLAY_HOTKEYS = ("auto", "start", "back", "guide", "y", "none")


def _read(values: Dict[str, Any]) -> Dict[str, Any]:
    """Saved values under their option names, those of older versions converted."""
    values = dict(values)
    for name, key in SAVED_KEYS.items():
        old = values.pop(name, None)
        if key in values:
            value = values.pop(key)
            values[name] = snap(name, value) if is_valid(name, value) else value
        elif old is not None and is_valid(name, old):
            values[name] = from_display_gamma(old) if name == "gamma" else from_percent(name, old)
    return values


def _written(values: Dict[str, Any]) -> Dict[str, Any]:
    return {SAVED_KEYS.get(key, key): value for key, value in values.items()}


class Settings:
    """The global settings and, for some games, a profile with their own color settings. While the game in use
    (see use_game) has a profile, its values are the ones read and changed; everything else is global."""

    def __init__(self, path: str):
        self._path = path
        self._values: Dict[str, Any] = dict(DEFAULTS)
        self._games: Dict[str, Dict[str, Any]] = {}
        self.game: Optional[str] = None  # the app id of the streamed game
        self.overlay_hotkey = ""  # "": none chosen yet
        self._load()

    def _load(self) -> None:
        try:
            with open(self._path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        games = stored.get("games")
        stored = _read(stored)
        for key, default in DEFAULTS.items():
            value = stored.get(key, default)
            if is_valid(key, value):  # a value of the wrong type is ignored
                self._values[key] = value
        if stored.get("overlay_hotkey") in OVERLAY_HOTKEYS:
            self.overlay_hotkey = stored["overlay_hotkey"]
        for appid, values in (games.items() if isinstance(games, dict) else ()):
            if isinstance(values, dict):
                values = _read(values)
                self._games[appid] = {key: values[key] if key in values and is_valid(key, values[key]) else DEFAULTS[key] for key in GAME_OPTIONS}

    def use_game(self, appid: Optional[str]) -> None:
        self.game = appid

    def has_profile(self) -> bool:
        return self.game in self._games

    def set_profile(self, enabled: bool) -> None:
        """Gives the game in use a profile, starting from the values shown now, or takes it away."""
        if self.game is None or enabled == self.has_profile():
            return
        if enabled:
            self._games[self.game] = {key: self._values[key] for key in GAME_OPTIONS}
        else:
            del self._games[self.game]
        self._save()

    def _own(self, key: str) -> Optional[Dict[str, Any]]:
        """The profile that holds `key` now, or None when it is a global value."""
        return self._games.get(self.game) if key in GAME_OPTIONS else None

    def get(self, key: str) -> Any:
        own = self._own(key)
        return self._values[key] if own is None else own[key]

    def get_global(self, key: str) -> Any:
        return self._values[key]

    def set(self, key: str, value: Any) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        own = self._own(key)
        (self._values if own is None else own)[key] = value
        self._save()

    def set_overlay_hotkey(self, value: str) -> None:
        if value in OVERLAY_HOTKEYS:
            self.overlay_hotkey = value
            self._save()

    def reset(self, keep: Optional[Dict[str, Any]] = None) -> None:
        """Back to the defaults, except for the values in `keep`. With a game's profile in use, only that
        profile is reset; otherwise only the global values are, and the profiles stay."""
        if self.has_profile():
            self._games[self.game] = {key: DEFAULTS[key] for key in GAME_OPTIONS}
        else:
            self._values = dict(DEFAULTS)
            self._values.update(keep or {})
        self._save()

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        tmp = "%s.%d.%d.tmp" % (self._path, os.getpid(), threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as handle:
            games = {appid: _written(values) for appid, values in self._games.items()}
            json.dump(dict(_written(self._values), games=games, overlay_hotkey=self.overlay_hotkey), handle, indent=2)
        os.replace(tmp, self._path)
