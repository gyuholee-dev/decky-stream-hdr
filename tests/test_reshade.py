import os
import socket
import struct
import tempfile
import threading
import unittest

from streamhdr import reshade


def text(value):
    data = value + b"\0"
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


class FakeGamescope(threading.Thread):
    """Answers like gamescope's Wayland server and records what it is told."""

    def __init__(self, path, has_protocol=True):
        super().__init__(daemon=True)
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(path)
        self.server.listen(1)
        self.has_protocol = has_protocol
        self.values = {}

    def run(self):
        client, _ = self.server.accept()
        buffer = b""
        while True:
            data = client.recv(4096)
            if not data:
                return
            buffer += data
            while len(buffer) >= 8:
                target, header = struct.unpack_from("=II", buffer)
                size, opcode = header >> 16, header & 0xFFFF
                if len(buffer) < size:
                    break
                body, buffer = buffer[8:size], buffer[size:]
                if target == 1 and opcode == 1 and self.has_protocol:  # get_registry
                    client.sendall(reshade.message(2, 0, struct.pack("=I", 6) + text(reshade.INTERFACE) + struct.pack("=I", 1)))
                elif target == 1 and opcode == 0:  # sync
                    client.sendall(reshade.message(struct.unpack("=I", body)[0], 0, struct.pack("=I", 0)))
                elif target == 4 and opcode == 3:  # set_uniform_variable
                    length = struct.unpack_from("=I", body)[0]
                    key = body[4:4 + length - 1].decode()
                    offset = 4 + length + (-length % 4)
                    self.values[key] = struct.unpack_from("=f", body, offset + 4)[0]


class SetUniformsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir="/tmp")  # a socket path must be short
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "gamescope-0")

    def test_values_reach_gamescope(self):
        server = FakeGamescope(self.path)
        server.start()
        reshade.set_uniforms(self.path, {"streamhdr_gain": 1.5, "streamhdr_saturation": 0.5})
        server.join(2)
        self.assertEqual(server.values, {"streamhdr_gain": 1.5, "streamhdr_saturation": 0.5})

    def test_a_gamescope_without_the_protocol_is_an_error(self):
        FakeGamescope(self.path, has_protocol=False).start()
        with self.assertRaises(OSError):
            reshade.set_uniforms(self.path, {"streamhdr_gain": 1.0})

    def test_socket_path(self):
        self.assertEqual(reshade.socket_path({}, "/run/user/1"), "/run/user/1/gamescope-0")
        self.assertEqual(reshade.socket_path({"GAMESCOPE_WAYLAND_DISPLAY": "g-1", "XDG_RUNTIME_DIR": "/x"}, "/y"), "/x/g-1")


if __name__ == "__main__":
    unittest.main()
