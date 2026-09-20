"""
Unit tests for the Rhinoceros 3D and Grasshopper MCP Bridge.
"""

import json
import urllib.request
import pytest

from rhino_mcp.bridge import start_server, stop_server, is_server_running


def test_rhino_server_lifecycle():
    port = start_server(port=0)
    assert port > 0
    assert is_server_running() is True

    try:
        # Test /health
        health_url = f"http://127.0.0.1:{port}/health"
        with urllib.request.urlopen(health_url, timeout=2.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["status"] == "healthy"
            assert "Rhinoceros" in data["product"]

        # Test /mcp initialize
        mcp_url = f"http://127.0.0.1:{port}/mcp"
        init_req = urllib.request.Request(
            mcp_url,
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(init_req, timeout=2.0) as resp:
            assert resp.status == 200
            init_data = json.loads(resp.read().decode("utf-8"))
            assert init_data["result"]["serverInfo"]["name"] == "rhino-mcp"

        # Test /mcp tools/list
        list_req = urllib.request.Request(
            mcp_url,
            data=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(list_req, timeout=2.0) as resp:
            assert resp.status == 200
            list_data = json.loads(resp.read().decode("utf-8"))
            names = [t["name"] for t in list_data["result"]["tools"]]
            assert "get_document_info" in names
            assert "create_geometry" in names
            assert "run_grasshopper" in names
            assert "capture_viewport" in names

        # Test tool call (mock outside Rhino)
        call_req = urllib.request.Request(
            mcp_url,
            data=json.dumps({
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "create_geometry",
                    "arguments": {"geometry_type": "box", "parameters": {"dx": 20, "dy": 15, "dz": 5}}
                }
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(call_req, timeout=2.0) as resp:
            assert resp.status == 200
            call_data = json.loads(resp.read().decode("utf-8"))
            assert call_data["result"]["isError"] is False

    finally:
        stop_server()
        assert is_server_running() is False
