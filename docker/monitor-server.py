#!/usr/bin/env python3
# =============================================================================
# Serve the Work Order Monitor and proxy the noVNC console through it
# =============================================================================
# The monitor is a single static HTML file.  It also embeds the container's
# noVNC console so the user can sign in to EAM without leaving the page.
#
# Embedding the console in an <iframe> means the browser loads it from the
# monitor's own origin, which keeps the console first-party: no CORS
# exceptions, no frame-header work-arounds and no second port to publish.
#
# This process therefore does two things:
#
#   1. It serves the static monitor files from MONITOR_DIR on a loopback
#      port (127.0.0.1:<internal-port>).
#
#   2. It listens on 0.0.0.0:<port> and forwards every connection:
#        * paths under /novnc/  -> the noVNC upstream (chromium:6080), with
#          the /novnc prefix stripped from the path
#        * the WebSocket path   -> the noVNC upstream, path unchanged
#        * everything else      -> the internal static server
#
# The forwarding is done at the byte level, so the WebSocket upgrade that
# carries the VNC traffic needs no special handling: websockify decides
# whether a request is an upgrade purely from the "Upgrade: websocket"
# header and ignores the request path entirely.
#
# Only the standard library is used, so the image needs no extra packages.
# The low-level helpers are modelled on docker/cdp-proxy.py, which solves
# the same problem for Chrome's DevTools endpoint.
# =============================================================================
import argparse
import functools
import os
import re
import socket
import socketserver
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

UPGRADE_HEADER = re.compile(rb"^upgrade[ \t]*:", re.IGNORECASE)
CONNECTION_HEADER = re.compile(rb"^connection[ \t]*:", re.IGNORECASE)


def log(message):
    print("[monitor-server] %s" % message, flush=True)


# -----------------------------------------------------------------------------
# Low level helpers (modelled on docker/cdp-proxy.py)
# -----------------------------------------------------------------------------
def read_head(sock):
    """Read up to and including the blank line that ends the HTTP headers.

    Returns (head, rest, complete).
    """
    buf = b""
    while b"\r\n\r\n" not in buf:
        try:
            chunk = sock.recv(65536)
        except OSError:
            return b"", b"", False
        if not chunk:
            return buf, b"", False
        buf += chunk
        if len(buf) > 4 * 1024 * 1024:
            return buf, b"", False
    head, rest = buf.split(b"\r\n\r\n", 1)
    return head, rest, True


def parse_headers(head):
    """Return (status_line, {lowercased-name: value})."""
    lines = head.split(b"\r\n")
    status = lines[0] if lines else b""
    headers = {}
    for line in lines[1:]:
        if b":" in line:
            key, value = line.split(b":", 1)
            headers[key.strip().lower()] = value.strip()
    return status, headers


def parse_request_line(head):
    """Return (method, path, version) from the request line."""
    lines = head.split(b"\r\n")
    request_line = lines[0] if lines else b""
    parts = request_line.split(b" ")
    method = parts[0] if len(parts) > 0 else b""
    path = parts[1] if len(parts) > 1 else b""
    version = parts[2] if len(parts) > 2 else b""
    return method, path, version


def is_websocket_upgrade(head):
    """True when the request asks for a WebSocket upgrade."""
    for line in head.split(b"\r\n")[1:]:
        if UPGRADE_HEADER.match(line):
            value = line.split(b":", 1)[1].strip().lower()
            if value == b"websocket":
                return True
    return False


def rebuild_head(head, new_path):
    """Return the request head with the request path replaced."""
    lines = head.split(b"\r\n")
    if not lines:
        return head
    parts = lines[0].split(b" ")
    if len(parts) >= 2:
        parts[1] = new_path
        lines[0] = b" ".join(parts)
    return b"\r\n".join(lines)


def force_connection_close(head):
    """Ask the upstream to close the connection after its response.

    Every request then stands on its own, which keeps the response framing
    (Content-Length vs. "read until EOF") unambiguous.
    """
    lines = head.split(b"\r\n")
    out = []
    seen = False
    for line in lines:
        if CONNECTION_HEADER.match(line):
            seen = True
            line = b"Connection: close"
        out.append(line)
    if not seen:
        out.append(b"Connection: close")
    return b"\r\n".join(out)


def inject_response_headers(head, extra):
    """Return the response head with additional header lines appended."""
    lines = head.split(b"\r\n")
    return b"\r\n".join(lines + list(extra))


def pump(source, destination, initial=b""):
    """Copy bytes from source to destination until EOF."""
    if initial:
        try:
            destination.sendall(initial)
        except OSError:
            return
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            destination.sendall(data)
    except OSError:
        pass
    finally:
        try:
            destination.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def relay_bidirectional(client, upstream, client_pending=b"", upstream_pending=b""):
    """Relay raw bytes in both directions (used for WebSocket upgrades).

    `client_pending` holds bytes already read from the client that belong to
    the tunneled stream; `upstream_pending` holds bytes already read from
    the upstream that belong to it.
    """
    threads = [
        threading.Thread(
            target=pump, args=(client, upstream, client_pending), daemon=True),
        threading.Thread(
            target=pump, args=(upstream, client, upstream_pending), daemon=True),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def connect_upstream(target, attempts=5, delay=0.5, timeout=10):
    """Connect to an upstream, retrying while it is still starting up."""
    last_error = None
    for _ in range(attempts):
        try:
            return socket.create_connection(target, timeout=timeout)
        except OSError as exc:
            last_error = exc
            time.sleep(delay)
    raise last_error


def send_error_response(client, status, message):
    """Send a short plain-text error response to the client."""
    body = message.encode("utf-8")
    head = (
        b"HTTP/1.1 " + status + b"\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"Content-Length: " + str(len(body)).encode("ascii") + b"\r\n"
        b"Access-Control-Allow-Origin: *\r\n"
        b"Connection: close\r\n"
        b"\r\n"
    )
    try:
        client.sendall(head + body)
    except OSError:
        pass


# -----------------------------------------------------------------------------
# The static file server (loopback only)
# -----------------------------------------------------------------------------
class MonitorFileHandler(SimpleHTTPRequestHandler):
    """Serve the monitor's static files."""

    server_version = "WorkOrderMonitor"

    def log_message(self, fmt, *args):
        log("static %s" % (fmt % args))


def start_static_server(directory, host, port):
    """Start the static file server in a daemon thread and return it."""
    handler = functools.partial(MonitorFileHandler, directory=directory)
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


# -----------------------------------------------------------------------------
# The front proxy
# -----------------------------------------------------------------------------
class ProxyHandler(socketserver.BaseRequestHandler):
    """Route one client connection to the right upstream."""

    def handle(self):
        client = self.request
        upstream = None
        try:
            client.settimeout(300)
            head, rest, complete = read_head(client)
            if not complete:
                return

            method, path, _version = parse_request_line(head)
            upgrade = is_websocket_upgrade(head)

            target, new_head = self.route(path, head)

            upstream = connect_upstream(target)
            upstream.settimeout(None)
            client.settimeout(None)

            if upgrade:
                # WebSocket handshake - there is no request body.  `rest`
                # holds any bytes the client already sent after the request
                # head, and `response_rest` holds the first bytes of the
                # tunneled stream that the upstream sent after its 101
                # response.
                upstream.sendall(new_head + b"\r\n\r\n")
                response_head, response_rest, ok = read_head(upstream)
                if not ok:
                    return
                client.sendall(response_head + b"\r\n\r\n")
                relay_bidirectional(client, upstream, rest, response_rest)
                return

            new_head = force_connection_close(new_head)
            upstream.sendall(new_head + b"\r\n\r\n")

            # Forward the request body (if any).
            _, request_headers = parse_headers(new_head)
            length = request_headers.get(b"content-length")
            body = rest
            if length is not None:
                try:
                    needed = int(length) - len(body)
                except ValueError:
                    return
                while needed > 0:
                    data = client.recv(min(65536, needed))
                    if not data:
                        return
                    body += data
                    needed -= len(data)
            if body:
                upstream.sendall(body)

            response_head, response_rest, ok = read_head(upstream)
            if not ok:
                return
            response_head = inject_response_headers(
                response_head, [b"Access-Control-Allow-Origin: *"])
            client.sendall(response_head + b"\r\n\r\n")
            if response_rest:
                client.sendall(response_rest)

            _, response_headers = parse_headers(response_head)
            encoding = response_headers.get(b"transfer-encoding", b"").lower()
            if b"chunked" in encoding:
                pump(upstream, client)
                return
            length = response_headers.get(b"content-length")
            if length is not None:
                try:
                    remaining = int(length) - len(response_rest)
                except ValueError:
                    return
                while remaining > 0:
                    data = upstream.recv(min(65536, remaining))
                    if not data:
                        return
                    client.sendall(data)
                    remaining -= len(data)
            else:
                # No length and no chunking - the body ends when the upstream
                # closes the connection.
                pump(upstream, client)
        except OSError as exc:
            log("connection error: %s" % exc)
        finally:
            for sock in (client, upstream):
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass

    def route(self, path, head):
        """Return (upstream_target, request_head) for this request path."""
        server = self.server
        prefix = server.novnc_prefix

        # An empty prefix disables the embedded console entirely.  It must be
        # checked first: an empty prefix would otherwise match every path.
        if prefix:
            if path == prefix or path.startswith(prefix + b"/"):
                stripped = path[len(prefix):]
                if not stripped.startswith(b"/"):
                    stripped = b"/" + stripped
                if stripped == b"/":
                    stripped = b"/vnc.html"
                return server.novnc_target, rebuild_head(head, stripped)

        if path == server.novnc_ws_path:
            # noVNC builds its WebSocket URL from the `host`/`port`/`path`
            # settings.  Depending on whether those settings are pinned, the
            # URL is either "/novnc/websockify" or "/websockify"; both are
            # routed here so the console connects either way.
            return server.novnc_target, head

        return server.static_target, head


class ProxyServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def parse_upstream(value):
    """Split "host:port" into a (host, port) tuple."""
    value = (value or "").strip()
    if not value:
        return ("chromium", 6080)
    if value.startswith("["):
        end = value.find("]")
        host = value[1:end] if end != -1 else value[1:]
        port = value[end + 2:] if end != -1 and value[end + 1:end + 2] == ":" else ""
    elif ":" in value:
        host, port = value.rsplit(":", 1)
    else:
        host, port = value, ""
    try:
        port = int(port) if port else 6080
    except ValueError:
        port = 6080
    return (host or "chromium", port)


def main():
    parser = argparse.ArgumentParser(
        description="Serve the Work Order Monitor and proxy noVNC through it.")
    parser.add_argument("--port", type=int,
                        default=int(os.environ.get("MONITOR_PORT", "8080")),
                        help="public port to listen on")
    parser.add_argument("--internal-port", type=int,
                        default=int(os.environ.get("MONITOR_INTERNAL_PORT", "8081")),
                        help="loopback port for the static file server")
    parser.add_argument("--dir", default=os.environ.get("MONITOR_DIR", "/app/monitor"),
                        help="directory holding the monitor's static files")
    parser.add_argument("--novnc-upstream",
                        default=os.environ.get("NOVNC_UPSTREAM", "chromium:6080"),
                        help="host:port of the noVNC/websockify server")
    parser.add_argument("--novnc-prefix",
                        default=os.environ.get("NOVNC_PREFIX", "/novnc"),
                        help="URL prefix under which noVNC is published")
    parser.add_argument("--novnc-ws-path",
                        default=os.environ.get("NOVNC_WS_PATH", "/websockify"),
                        help="WebSocket path noVNC may build from its settings")
    args = parser.parse_args()

    directory = os.path.abspath(args.dir)
    if not os.path.isdir(directory):
        log("monitor directory %s does not exist" % directory)
        return 1

    novnc_target = parse_upstream(args.novnc_upstream)
    static_target = ("127.0.0.1", args.internal_port)

    static_server = start_static_server(directory, "127.0.0.1", args.internal_port)
    log("serving %s on 127.0.0.1:%d" % (directory, args.internal_port))

    server = ProxyServer(("0.0.0.0", args.port), ProxyHandler)
    server.novnc_target = novnc_target
    server.static_target = static_target
    server.novnc_prefix = args.novnc_prefix.encode("ascii")
    server.novnc_ws_path = args.novnc_ws_path.encode("ascii")

    log("listening on 0.0.0.0:%d" % args.port)
    log("noVNC upstream %s:%d (prefix %s, ws path %s)" % (
        novnc_target[0], novnc_target[1],
        args.novnc_prefix, args.novnc_ws_path))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        static_server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
