"""
Rhino Startup Script for MCP Bridge
==================================
Run directly inside Rhinoceros 3D:
    _-RunPythonScript "rhino_mcp/startup.py"
"""

from rhino_mcp.bridge import start_server

if __name__ == "__main__":
    port = start_server()
    print(f"[RhinoMCP] Bridge initialized on port {port}.")
