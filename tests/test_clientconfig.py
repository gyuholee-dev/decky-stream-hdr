import os
import tempfile
import unittest

from streamhdr import clientconfig

SAMPLE = '"streaming_v2"\n{\n\t"ClientConfig"\t\t"%s"\n}\n'


def config_hex(width: int, height: int) -> str:
    def varint(value):
        out = b""
        while True:
            byte = value & 0x7F
            value >>= 7
            out += bytes([byte | (0x80 if value else 0)])
            if not value:
                return out

    return (b"\x08\x03" + b"\x10" + varint(width) + b"\x18" + varint(height) + b"\x82\x01\x03abc").hex()


class ClientConfigTests(unittest.TestCase):
    def test_reads_the_resolution_limit(self):
        self.assertEqual(clientconfig.parse_resolution_limit(SAMPLE % config_hex(2560, 1440)), (2560, 1440))

    def test_no_limit_means_none(self):
        self.assertIsNone(clientconfig.parse_resolution_limit(SAMPLE % config_hex(0, 0)))
        self.assertIsNone(clientconfig.parse_resolution_limit('"other" "1"'))
        self.assertIsNone(clientconfig.parse_resolution_limit(SAMPLE % "zz"))
        self.assertIsNone(clientconfig.parse_resolution_limit(SAMPLE % "08"))

    def test_reads_the_file_of_the_steam_user(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "userdata", "1", "config")
            os.makedirs(folder)
            with open(os.path.join(folder, "localconfig.vdf"), "w") as handle:
                handle.write(SAMPLE % config_hex(1920, 1080))
            self.assertEqual(clientconfig.read_resolution_limit(root), (1920, 1080))
            self.assertIsNone(clientconfig.read_resolution_limit(os.path.join(root, "missing")))


if __name__ == "__main__":
    unittest.main()
