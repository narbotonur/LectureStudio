"""A short-lived, upload-only phone inbox on a selected private interface."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
from pathlib import Path
import re
import secrets
import shutil
import socket
from threading import BoundedSemaphore, Event, Thread
from time import monotonic
from urllib.parse import unquote
from uuid import uuid4


AUDIO_EXTENSIONS = frozenset('.wav .mp3 .m4a .aac .flac .ogg .webm .mp4'.split())
EXTENSIONS = AUDIO_EXTENSIONS | frozenset('.pdf .pptx .docx .txt .md .jpg .jpeg .png .webp .bmp'.split())
MAX_BYTES = 150 * 1024 * 1024
PRIVATE_RANGES = tuple(ipaddress.ip_network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))

_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Send to Lecture Studio</title>
<style>body{margin:3rem auto;padding:0 1.25rem;max-width:28rem;font:1rem/1.5 system-ui;background:#171c21;color:#f0f4f5}
input,button{box-sizing:border-box;display:block;margin-top:1rem;max-width:100%;font:inherit}button{padding:.65rem 1rem;
border:0;border-radius:.5rem;background:#a7e5cb;color:#171c21} p{overflow-wrap:anywhere}</style>
<h1>Send to Lecture Studio</h1><p>Choose a study file, photo, or recording up to 150 MB.</p>
<input id="file" aria-label="Choose file" type="file"><button id="send">Send file</button>
<p id="status" role="status"></p><script src="client.js" defer></script></html>"""

_CLIENT = """const input = document.querySelector('#file');
const button = document.querySelector('#send');
const output = document.querySelector('#status');
button.onclick = async () => {
  const file = input.files[0];
  if (!file) { output.textContent = 'Choose a file first.'; return; }
  button.disabled = true;
  output.textContent = 'Sending…';
  try {
    const result = await fetch('upload', {method:'POST', headers:{
      'Content-Type':'application/octet-stream','X-File-Name':encodeURIComponent(file.name)}, body:file});
    output.textContent = await result.text();
    if (result.ok) input.value = '';
  } catch { output.textContent = 'Transfer did not finish. Check the Wi-Fi and desktop receiver.'; }
  finally { button.disabled = false; }
};"""


def private_interfaces():
    import psutil
    return sorted({row.address for rows in psutil.net_if_addrs().values() for row in rows
                   if row.family == socket.AF_INET and
                   any(ipaddress.ip_address(row.address) in net for net in PRIVATE_RANGES)})


def incoming_files(root):
    inbox = Path(root) / 'phone-inbox'
    return sorted((path for path in inbox.glob('*/*') if path.is_file() and
                   path.suffix.lower() in EXTENSIONS), reverse=True)


def _filename(encoded):
    try:
        original = unquote(encoded, errors='strict')
    except UnicodeError:
        raise ValueError('The file name could not be read.') from None
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', original).strip(' .')
    if Path(name).suffix.lower() not in EXTENSIONS or len(name) > 140:
        raise ValueError('Choose a supported audio, photo, or course file with a shorter name.')
    if re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', name.split('.')[0], re.I):
        name = '_' + name
    return name


class PhoneInbox:
    def __init__(self, root, address, *, lifetime=600, test_loopback=False):
        ip = ipaddress.ip_address(address)
        if not (any(ip in net for net in PRIVATE_RANGES) or test_loopback and ip.is_loopback):
            raise ValueError('Choose a private Wi-Fi or hotspot interface.')
        self.directory = Path(root) / 'phone-inbox'
        self.directory.mkdir(parents=True, exist_ok=True)
        self._prefix = '/' + secrets.token_urlsafe(18) + '/'
        self._deadline = monotonic() + lifetime
        self._stopped = Event()
        self._upload = BoundedSemaphore(1)
        server = _ReceiverServer((address, 0), _Handler)
        server.inbox = self
        host, port = server.server_address
        self.host = f'{host}:{port}'
        self.origin = 'http://' + self.host
        self.url = self.origin + self._prefix
        self._server = server
        self._thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .15}, daemon=True)
        self._thread.start()

    def remaining(self):
        return max(0, int(self._deadline - monotonic() + .999)) if not self._stopped.is_set() else 0

    def stop(self):
        if not self._stopped.is_set():
            self._stopped.set()
            self._server.shutdown()
            self._server.server_close()


class _ReceiverServer(ThreadingHTTPServer):
    request_queue_size = 8

    def __init__(self, *args):
        self._slots = BoundedSemaphore(8)
        super().__init__(*args)

    def process_request(self, request, address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self._slots.release()


class _Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(12)
        super().setup()

    def log_message(self, *_):
        pass

    def _send(self, status, message, mime='text/plain'):
        payload = message.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', f'{mime}; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def _check(self, suffix):
        inbox = self.server.inbox
        if (self.headers.get('Host') != inbox.host or not self.path.isascii()
                or not secrets.compare_digest(self.path, inbox._prefix + suffix)):
            self._send(404, 'This link is unavailable.')
            return False
        if not inbox.remaining():
            self._send(410, 'This transfer session expired. Open a new link in Lecture Studio.')
            return False
        return True

    def do_GET(self):
        script = self.path.endswith('/client.js')
        if self._check('client.js' if script else ''):
            self._send(200, _CLIENT if script else _PAGE, 'text/javascript' if script else 'text/html')

    def do_POST(self):
        inbox = self.server.inbox
        if not self._check('upload'):
            return
        if (self.headers.get('Origin') != inbox.origin or self.headers.get('Content-Type') != 'application/octet-stream'
                or self.headers.get('Transfer-Encoding') is not None):
            self._send(403, 'Open the transfer page directly on your phone.')
            return
        try:
            filename = _filename(self.headers.get('X-File-Name', ''))
            lengths = self.headers.get_all('Content-Length', [])
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
                raise ValueError('The file size was not supplied.')
            size = int(lengths[0])
            if not 0 < size <= MAX_BYTES:
                self._send(413, 'Choose a nonempty file up to 150 MB.')
                return
        except ValueError as exc:
            self._send(400, str(exc))
            return
        if not inbox._upload.acquire(blocking=False):
            self._send(429, 'Another transfer is in progress. Try again when it finishes.')
            return
        folder = inbox.directory / uuid4().hex
        saved = False
        try:
            folder.mkdir()
            with (folder / 'upload.part').open('xb') as output:
                while size:
                    if not inbox.remaining():
                        raise OSError('Session ended.')
                    chunk = self.rfile.read1(min(size, 1 << 16))
                    if not chunk:
                        raise OSError('Upload ended early.')
                    output.write(chunk)
                    size -= len(chunk)
            if not inbox.remaining():
                raise OSError('Session ended.')
            (folder / 'upload.part').rename(folder / filename)
            saved = True
        except OSError:
            self._send(500, 'The file was not saved. Check the receiver and available disk space.')
        finally:
            if not saved:
                shutil.rmtree(folder, ignore_errors=True)
            inbox._upload.release()
        if saved:
            self._send(201, 'File received by Lecture Studio.')
