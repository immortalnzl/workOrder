#!/usr/bin/env python3
"""
EAM Export HTTP Server - Entry Point
====================================
Thin wrapper that delegates to the server module.
"""

from browser_automation.server import run_server

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='EAM Export HTTP Server')
    parser.add_argument('--port', type=int, default=8765, help='Port to listen on')
    parser.add_argument('--host', default='0.0.0.0',
                        help='Interface to bind (0.0.0.0 for containers)')
    args = parser.parse_args()
    run_server(args.port, args.host)