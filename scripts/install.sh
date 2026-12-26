#!/bin/sh
# Installs or updates StreamHDR through the Decky Loader that is running on this device.
# Run it in a terminal in desktop mode (Decky Loader must be installed):
#
#   curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/latest/download/install.sh | sh
#
# It finds the latest release (or the one named by STREAMHDR_VERSION, such as a pre-release, which is never the latest), reads the checksum published with it and asks Decky to install the zip.
# Decky downloads the zip itself and refuses it when the checksum does not match.
# The zip is downloaded and checked here before Decky is asked to install it.
# Testing: STREAMHDR_ZIP_URL and STREAMHDR_SHA256 name a zip and its checksum instead of the latest release.
set -eu

REPO="gyuholee-dev/decky-stream-hdr"
DECKY="http://127.0.0.1:1337"

fail() {
    echo "Error: $*" >&2
    exit 1
}

for tool in curl python3; do
    command -v "$tool" >/dev/null 2>&1 || fail "$tool is required."
done

curl -fsS -m 5 "$DECKY/auth/token" >/dev/null 2>&1 || fail "Decky Loader is not running. Install it first from https://decky.xyz/ and try again."

if [ -n "${STREAMHDR_ZIP_URL:-}" ]; then
    zip_url="$STREAMHDR_ZIP_URL"
    checksum="${STREAMHDR_SHA256:-}"
    [ -n "$checksum" ] || fail "STREAMHDR_SHA256 is required with STREAMHDR_ZIP_URL."
    version="test"
else
    if [ -n "${STREAMHDR_VERSION:-}" ]; then
        version="${STREAMHDR_VERSION#v}"
        tag="v$version"
    else
        echo "Looking for the latest release"
        tag_url=$(curl -fsSL -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest") || fail "Could not reach GitHub."
        tag="${tag_url##*/}"
        version="${tag#v}"
        [ -n "$version" ] && [ "$version" != "latest" ] || fail "Could not find a release."
    fi
    zip_url="https://github.com/$REPO/releases/download/$tag/decky-stream-hdr-$version.zip"
    checksum=$(curl -fsSL "$zip_url.sha256" | cut -d' ' -f1) || fail "Could not read the checksum of release $version."
    [ "${#checksum}" -eq 64 ] || fail "The checksum of release $version is not valid."
fi

# Decky removes the installed plugin before it checks the checksum, so the zip is checked here first and a
# damaged download never gets as far as Decky.
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT
echo "Downloading StreamHDR $version"
curl -fsSL -o "$workdir/plugin.zip" "$zip_url" || fail "Could not download $zip_url"
actual=$(sha256sum "$workdir/plugin.zip" | cut -d' ' -f1)
[ "$actual" = "$checksum" ] || fail "The downloaded file does not match its checksum. Nothing was installed."

echo "Installing StreamHDR $version"
script="$workdir/install.py"
cat > "$script" <<'PYTHON'
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request

url, checksum, version = sys.argv[1:4]
HOST, PORT = "127.0.0.1", 1337
CALL, REPLY, RECEIVED, ERROR = 0, 1, 3, -1
INSTALL, REINSTALL = 0, 1
PLUGIN_DIR_NAMES = ("decky-stream-hdr",)


class Closed(Exception):
    """Decky closed the connection."""


def fail(message):
    print("Error: " + message, file=sys.stderr)
    sys.exit(1)


def already_installed():
    # Decky keeps its plugins in the "plugins" folder of its home; ask the file system where it is.
    for home in (os.path.expanduser("~/homebrew/plugins"),):
        if any(os.path.isdir(os.path.join(home, name)) for name in PLUGIN_DIR_NAMES):
            return True
    return False


token = urllib.request.urlopen("http://%s:%d/auth/token" % (HOST, PORT), timeout=5).read().decode().strip()
sock = socket.create_connection((HOST, PORT), timeout=120)
key = base64.b64encode(os.urandom(16)).decode()
request = (
    "GET /ws?auth=%s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nOrigin: https://steamloopback.host\r\n\r\n"
) % (token, HOST, PORT, key)
sock.sendall(request.encode())

buffer = b""
while b"\r\n\r\n" not in buffer:
    chunk = sock.recv(4096)
    if not chunk:
        fail("Decky closed the connection.")
    buffer += chunk
head, buffer = buffer.split(b"\r\n\r\n", 1)
if b" 101 " not in head.split(b"\r\n", 1)[0]:
    fail("Decky refused the connection: " + head.split(b"\r\n", 1)[0].decode(errors="replace"))


def read_exactly(count):
    global buffer
    while len(buffer) < count:
        chunk = sock.recv(4096)
        if not chunk:
            raise Closed()
        buffer += chunk
    data, buffer = buffer[:count], buffer[count:]
    return data


def send_frame(opcode, payload):
    mask = os.urandom(4)
    length = len(payload)
    header = bytes([0x80 | opcode])
    if length < 126:
        header += bytes([0x80 | length])
    elif length < 65536:
        header += bytes([0x80 | 126]) + struct.pack(">H", length)
    else:
        header += bytes([0x80 | 127]) + struct.pack(">Q", length)
    sock.sendall(header + mask + bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload)))


def receive_message():
    text = b""
    while True:
        first, second = read_exactly(2)
        opcode, length = first & 0x0F, second & 0x7F
        if length == 126:
            length = struct.unpack(">H", read_exactly(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", read_exactly(8))[0]
        payload = read_exactly(length)
        if opcode == 8:
            raise Closed()
        if opcode == 9:
            send_frame(10, payload)
            continue
        if opcode in (1, 0):
            text += payload
            if first & 0x80:
                return json.loads(text.decode())


def send_json(message):
    send_frame(1, json.dumps(message).encode())


EVENT = 5
PROMPT = "loader/add_plugin_install_prompt"
next_id = 0
request_id = None


def call(route, *args):
    """Calls a Decky backend method and returns its result. The install prompt that Decky announces while
    a call is running is remembered."""
    global next_id, request_id
    next_id += 1
    this_id = next_id
    send_json({"type": CALL, "route": route, "args": list(args), "id": this_id})
    while True:
        message = receive_message()
        if message.get("type") == EVENT and message.get("event") == PROMPT:
            request_id = message["args"][2]
            continue
        if message.get("id") != this_id:
            continue
        send_json({"type": RECEIVED, "id": this_id})
        if message.get("type") == ERROR:
            fail("Decky refused: " + str(message.get("error")))
        return message.get("result")


def package_file():
    return os.path.join(os.path.expanduser("~/homebrew/plugins"), PLUGIN_DIR_NAMES[0], "package.json")


def package_stamp():
    """Identifies the installed package.json file, so that a replaced file can be told from an untouched one."""
    try:
        info = os.stat(package_file())
        return (info.st_ino, info.st_ctime_ns)
    except OSError:
        return None


def installed_version():
    try:
        with open(package_file(), encoding="utf-8") as handle:
            return json.load(handle).get("version")
    except (OSError, ValueError):
        return None


# Decky asks for a confirmation before it installs anything; it normally shows a window in game mode.
# Running this script is the confirmation, so it is given here.
stamp_before = package_stamp()
install_type = REINSTALL if already_installed() else INSTALL
call("utilities/install_plugin", url, "StreamHDR", version, checksum, install_type)
sock.settimeout(10)
while request_id is None:
    try:
        message = receive_message()
    except socket.timeout:
        fail("Decky did not answer the install request.")
    if message.get("type") == EVENT and message.get("event") == PROMPT:
        request_id = message["args"][2]
sock.settimeout(300)
try:
    call("utilities/confirm_plugin_install", request_id)
except (Closed, ConnectionError, socket.timeout):
    pass  # Decky reloads its plugins when an install is done, which ends this connection




# Wait until Decky answers again, then check which version is in place.
deadline = time.time() + 60
while time.time() < deadline:
    try:
        urllib.request.urlopen("http://%s:%d/auth/token" % (HOST, PORT), timeout=3).read()
        break
    except OSError:
        time.sleep(1)
time.sleep(2)
found = installed_version()
if found is None or package_stamp() == stamp_before or (version != "test" and found != version):
    fail("Decky did not install the plugin (version found: %s). Check your connection and try again." % found)
print("StreamHDR %s was installed. Open the Decky menu in game mode to use it." % (found or version))
PYTHON
python3 "$script" "$zip_url" "$checksum" "$version"
