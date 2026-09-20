"""
Rhinoceros MCP Command-Line Runner
==================================
Usage:
    python -m rhino_mcp           # Starts the local HTTP MCP Bridge
"""

import sys
import time
import argparse
from .bridge import start_server, stop_server, PRODUCT_NAME


def main():
    parser = argparse.ArgumentParser(description=f"{PRODUCT_NAME} MCP Bridge")
    parser.add_argument("--port", type=int, default=9883, help="Preferred port (default: 9883, 0 for dynamic)")
    args = parser.parse_args()

    port = start_server(port=args.port)
    print(f"{PRODUCT_NAME} MCP Bridge listening on http://127.0.0.1:{port}/mcp")
    print("Registered with shared Autodesk & AEC Fleet Registry.")
    print("Press Ctrl+C to terminate.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping server...")
        stop_server()


if __name__ == "__main__":
    main()
