#!/usr/bin/env python3
# =============================================================================
# Expose Chrome's DevTools Protocol endpoint on all interfaces
# =============================================================================
# Chrome 136+ removed the `--remote-debugging-address` switch, so the DevTools
# HTTP server always binds to the loopback interface.  Inside a container that
# makes it unreachable from sibling containers - and the exporter lives in the
# `eam-server` container, not next to the browser.
#
# This proxy listens on 0.0.0.0:<listen-port> and forwards to
# 127.0.0.1:<target-port>.  Two details have to be corrected on the way:
#
#   1. Chrome rejects requests whose `Host` header is neither an IP literal
#      nor "localhost" ("Host header is specified and is not an IP address or
#      localhost.").  A DNS name such as `chromium` therefore has to be
#      rewritten to the container's own IP address.
#
#   2. Chrome derives `webSocketDebuggerUrl` from the `Host` header it
#      received, so the rewrite in (1) also yields a WebSocket URL that the
#      client can actually reach.  Requests that already carry an acceptable
#      host (an IP literal or "localhost") are passed through untouched, which
#      keeps the endpoint usable from the Docker host as well.
#
# Only the standard library is used, so the image needs no extra packages.
# =============================================================================
import argparse
import re
import socket
import sys
import threading
import time

HOST_HEADER = re.compile(rb"^host[ \t]*:", re.IGNORECASE)
UPGRADE_HEADER = re.compile(rb"^upgrade[ \t]*:", re.IGNORECASE)
CONNECTION_HEADER = re.compile(rb"^connection[ \t]*:", re.IGNORECASE)


def log(message):
    print("[cdp-proxy] %s" % message, flush=True)


def local_ip():
    """Return this container's IP address (best effort)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packets are sent - this only asks the kernel which source address
        # would be used for the default route.
        probe.connect(("8.8.8.8", 80))
        return probe.getsockname()[0]
    except OSError:
        pass
    finally:
        probe.close()
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


def host_is_acceptable(value):
    """True when Chrome accepts this value in the `Host` header."""
    if isinstance(value, bytes):
        try:
            value = value.decode("ascii")
        except UnicodeDecodeError:
            return False
    host = value.strip().lower()
    if not host:
        return False
    if host.startswith("["):
        end = host.find("]")
        name = host[1:end] if end != -1 else host[1:]
    else:
        name = host.split(":", 1)[0]
    if name in ("localhost", "localhost.localdomain") or name.startswith("localhost."):
        return True
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(family, name)
            return True
        except OSError:
            continue
    return False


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


def rewrite_request(head, own_ip, listen_port):
    """Rewrite the Host header when Chrome would reject it.

    Returns (new_head, is_websocket_upgrade).
    """
    lines = head.split(b"\r\n")
    out = []
    host_seen = False
    upgrade = False
    for line in lines:
        if HOST_HEADER.match(line):
            host_seen = True
            value = line.split(b":", 1)[1].strip()
            if not host_is_acceptable(value):
                line = b"Host: %s:%d" % (own_ip.encode("ascii"), listen_port)
        elif UPGRADE_HEADER.match(line):
            upgrade = True
        out.append(line)
    if not host_seen:
        out.append(b"Host: %s:%d" % (own_ip.encode("ascii"), listen_port))
    if not upgrade:
        # Ask Chrome to close the connection after the response.  Every
        # request then stands on its own, which keeps the Host rewrite
        # correct even when the client reuses the connection.
        out.append(b"Connection: close")
    return b"\r\n".join(out), upgrade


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
    Chrome that belong to it.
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


def connect_upstream(target, attempts=30, delay=1.0):
    """Connect to Chrome, retrying while it is still starting up."""
    last_error = None
    for _ in range(attempts):
        try:
            return socket.create_connection(target, timeout=10)
        except OSError as exc:
            last_error = exc
            time.sleep(delay)
    raise last_error


def handle(client, target, listen_port, own_ip):
    upstream = None
    try:
        upstream = connect_upstream(target)
        upstream.settimeout(None)
        client.settimeout(None)

        while True:
            head, rest, complete = read_head(client)
            if not complete:
                return

            new_head, upgrade = rewrite_request(head, own_ip, listen_port)
            upstream.sendall(new_head + b"\r\n\r\n")

            if upgrade:
                # WebSocket handshake - there is no request body.  `rest`
                # holds any bytes the client already sent after the request
                # head, and `response_rest` holds the first bytes of the
                # tunneled stream that Chrome sent after its 101 response.
                response_head, response_rest, ok = read_head(upstream)
                if not ok:
                    return
                client.sendall(response_head + b"\r\n\r\n")
                relay_bidirectional(client, upstream, rest, response_rest)
                return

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
                # No length and no chunking - the body ends when Chrome closes
                # the connection.
                pump(upstream, client)
                return
            # The response is complete; wait for the next request.
    except OSError as exc:
        log("connection error: %s" % exc)
    finally:
        for sock in (client, upstream):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass


def main():
    parser = argparse.ArgumentParser(description="Chrome DevTools TCP proxy")
    parser.add_argument("--listen-host", default="0.0.0.0")
    parser.add_argument("--listen-port", type=int, default=9223)
    parser.add_argument("--target-host", default="127.0.0.1")
    parser.add_argument("--target-port", type=int, default=9222)
    args = parser.parse_args()

    own_ip = local_ip()
    target = (args.target_host, args.target_port)
    log("forwarding %s:%d -> %s:%d (advertised host %s:%d)" % (
        args.listen_host, args.listen_port,
        args.target_host, args.target_port,
        own_ip, args.listen_port))

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((args.listen_host, args.listen_port))
    server.listen(128)
    log("listening")

    try:
        while True:
            client, _ = server.accept()
            thread = threading.Thread(
                target=handle,
                args=(client, target, args.listen_port, own_ip),
                daemon=True,
            )
            thread.start()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
