"""Sets the values of the ReShade effect gamescope is running, over its gamescope_reshade Wayland protocol.

The effect's settings are uniforms named by a `source` annotation. A new value is used from the next frame,
without compiling the effect again, which a change of the effect's file would do. gamescope keeps the values by
name until another program loads an effect through the same protocol.
"""
from __future__ import annotations

import os
import socket
import struct
from typing import Dict, Tuple

INTERFACE = b"gamescope_reshade"
DISPLAY_ID, REGISTRY_ID = 1, 2
SYNC, GET_REGISTRY = 0, 1  # requests of wl_display
BIND = 0  # of wl_registry
DESTROY, SET_UNIFORM_VARIABLE = 0, 3  # of gamescope_reshade


def _string(text: bytes) -> bytes:
    return _array(text + b"\0")


def _array(data: bytes) -> bytes:
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


def message(target: int, opcode: int, body: bytes = b"") -> bytes:
    return struct.pack("=II", target, (8 + len(body)) << 16 | opcode) + body


class _Connection:
    def __init__(self, path: str, timeout: float) -> None:
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.settimeout(timeout)
        self.socket.connect(path)
        self.buffer = b""

    def send(self, data: bytes) -> None:
        self.socket.sendall(data)

    def read(self) -> Tuple[int, int, bytes]:
        while True:
            if len(self.buffer) >= 8:
                target, header = struct.unpack_from("=II", self.buffer)
                size = header >> 16
                if len(self.buffer) >= size >= 8:
                    body, self.buffer = self.buffer[8:size], self.buffer[size:]
                    return target, header & 0xFFFF, body
            data = self.socket.recv(4096)
            if not data:
                raise OSError("gamescope closed the connection")
            self.buffer += data

    def roundtrip(self, callback_id: int):
        """Yields the events until gamescope has handled everything sent so far."""
        self.send(message(DISPLAY_ID, SYNC, struct.pack("=I", callback_id)))
        while True:
            target, opcode, body = self.read()
            if target == callback_id:
                return
            if target == DISPLAY_ID and opcode == 0:  # wl_display.error
                raise OSError("gamescope refused a request: %s" % body[12:].split(b"\0")[0].decode(errors="replace"))
            yield target, opcode, body


def set_uniforms(socket_path: str, values: Dict[str, float], timeout: float = 5.0) -> None:
    """Gives each uniform (by its source name) its new float value. Raises OSError when that fails."""
    connection = _Connection(socket_path, timeout)
    try:
        connection.send(message(DISPLAY_ID, GET_REGISTRY, struct.pack("=I", REGISTRY_ID)))
        name = None
        for target, opcode, body in connection.roundtrip(3):
            if target == REGISTRY_ID and opcode == 0:  # wl_registry.global
                number, length = struct.unpack_from("=II", body)
                if body[8:8 + length - 1] == INTERFACE:
                    name = number
        if name is None:
            raise OSError("this gamescope has no %s protocol" % INTERFACE.decode())
        reshade_id = 4
        connection.send(message(REGISTRY_ID, BIND, struct.pack("=I", name) + _string(INTERFACE) + struct.pack("=II", 1, reshade_id)))
        for key, value in values.items():
            connection.send(message(reshade_id, SET_UNIFORM_VARIABLE, _string(key.encode()) + _array(struct.pack("=f", value))))
        connection.send(message(reshade_id, DESTROY))
        for _ in connection.roundtrip(5):
            pass
    finally:
        connection.socket.close()


def socket_path(variables: Dict[str, str], runtime_dir: str) -> str:
    """Where gamescope's Wayland server listens, from gamescope's environment variables."""
    name = variables.get("GAMESCOPE_WAYLAND_DISPLAY") or "gamescope-0"
    return name if os.path.isabs(name) else os.path.join(variables.get("XDG_RUNTIME_DIR") or runtime_dir, name)
