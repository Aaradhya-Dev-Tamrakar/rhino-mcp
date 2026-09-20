"""
Rhinoceros 3D & Grasshopper MCP Bridge Core
===========================================
Model Context Protocol (MCP) server for Rhinoceros 3D and Grasshopper.
Executes geometric and parametric operations in Rhino's document context.
"""

import sys
import os
import io
import json
import time
import tempfile
import base64
import traceback
import threading
import http.server
import socketserver
from typing import Dict, Any, Optional

try:
    import Rhino
    import rhinoscriptsyntax as rs
    IN_RHINO = True
except ImportError:
    Rhino = None
    rs = None
    IN_RHINO = False

try:
    import Grasshopper as gh
    HAS_GH = True
except ImportError:
    gh = None
    HAS_GH = False

SERVER_HOST = "127.0.0.1"
DEFAULT_PORT = 9883
PRODUCT_NAME = "Rhinoceros 3D & Grasshopper"

# Server state
_httpd: Optional[socketserver.TCPServer] = None
_server_thread: Optional[threading.Thread] = None
_actual_port: int = 0


# ---------------------------------------------------------------------------
# Registry Helpers (%LOCALAPPDATA%\AutodeskMCP\registry.json)
# ---------------------------------------------------------------------------

def get_registry_path() -> str:
    """Returns the platform-specific path to the shared Autodesk/AEC MCP registry."""
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            base_dir = os.path.join(local_app_data, "AutodeskMCP")
        else:
            base_dir = os.path.join(os.path.expanduser("~"), "AppData", "Local", "AutodeskMCP")
    else:
        base_dir = os.path.join(os.path.expanduser("~"), ".autodesk_mcp")

    os.makedirs(base_dir, exist_ok=True)
    return os.path.join(base_dir, "registry.json")


def register_with_fleet(port: int, pid: Optional[int] = None) -> None:
    """Registers this Rhino instance in the shared fleet registry."""
    try:
        reg_file = get_registry_path()
        data = {"version": "1.0", "updated_at": None, "instances": {}}

        if os.path.exists(reg_file):
            try:
                with open(reg_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict) and "instances" in loaded:
                        data = loaded
            except Exception:
                pass

        pid = pid or os.getpid()
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        rhino_ver = f"Rhino {Rhino.RhinoApp.Version}" if IN_RHINO else "Standalone"

        data["updated_at"] = now_iso
        data["instances"]["rhino"] = {
            "product": PRODUCT_NAME,
            "host": SERVER_HOST,
            "port": port,
            "pid": pid,
            "protocol": "http",
            "endpoint": "/mcp",
            "health": "/health",
            "version": str(rhino_ver),
            "registered_at": now_iso
        }

        temp_dir = os.path.dirname(reg_file)
        with tempfile.NamedTemporaryFile("w", dir=temp_dir, delete=False, encoding="utf-8", prefix="reg_", suffix=".tmp") as f:
            temp_name = f.name
            json.dump(data, f, indent=2)
        os.replace(temp_name, reg_file)
    except Exception:
        pass


def unregister_from_fleet() -> None:
    """Removes this Rhino instance from the fleet registry on exit."""
    try:
        reg_file = get_registry_path()
        if not os.path.exists(reg_file):
            return

        with open(reg_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        if "instances" in data and "rhino" in data["instances"]:
            del data["instances"]["rhino"]
            data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            temp_dir = os.path.dirname(reg_file)
            with tempfile.NamedTemporaryFile("w", dir=temp_dir, delete=False, encoding="utf-8", prefix="reg_", suffix=".tmp") as f:
                temp_name = f.name
                json.dump(data, f, indent=2)
            os.replace(temp_name, reg_file)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Rhino Tools
# ---------------------------------------------------------------------------

def tool_get_document_info(args: Dict[str, Any]) -> Dict[str, Any]:
    """Retrieves document layers, units, object counts, and active viewports from Rhino."""
    if not IN_RHINO:
        return {"mock": True, "message": "Running outside Rhino runtime."}

    doc = Rhino.RhinoDoc.ActiveDoc
    if not doc:
        return {"document": None, "message": "No active Rhino document."}

    doc_name = doc.Name or "Untitled"
    unit_system = str(doc.ModelUnitSystem)
    object_count = doc.Objects.Count

    layers = []
    for layer in doc.Layers:
        layers.append({
            "name": layer.Name,
            "full_path": layer.FullPath,
            "color": f"#{layer.Color.R:02x}{layer.Color.G:02x}{layer.Color.B:02x}",
            "visible": layer.IsVisible
        })

    viewports = [v.Name for v in doc.Views.GetStandardViews()]

    return {
        "document_name": doc_name,
        "units": unit_system,
        "object_count": object_count,
        "layer_count": len(layers),
        "layers": layers,
        "viewports": viewports
    }


def tool_create_geometry(args: Dict[str, Any]) -> Dict[str, Any]:
    """Creates geometric primitives in Rhino (box, sphere, cylinder, NURBS curve)."""
    if not IN_RHINO:
        return {"mock": True, "created": args.get("geometry_type")}

    geom_type = args.get("geometry_type", "box").lower()
    params = args.get("parameters", {})

    created_id = None
    if geom_type == "box":
        # Box from min/max corners
        dx = float(params.get("dx", 10.0))
        dy = float(params.get("dy", 10.0))
        dz = float(params.get("dz", 10.0))
        corners = [
            (0, 0, 0), (dx, 0, 0), (dx, dy, 0), (0, dy, 0),
            (0, 0, dz), (dx, 0, dz), (dx, dy, dz), (0, dy, dz)
        ]
        created_id = str(rs.AddBox(corners))

    elif geom_type == "sphere":
        center = params.get("center", [0, 0, 0])
        radius = float(params.get("radius", 5.0))
        created_id = str(rs.AddSphere(center, radius))

    elif geom_type == "cylinder":
        base_pt = params.get("base", [0, 0, 0])
        height = float(params.get("height", 10.0))
        radius = float(params.get("radius", 4.0))
        plane = rs.WorldXYPlane()
        created_id = str(rs.AddCylinder(plane, height, radius))

    elif geom_type == "nurbs_curve":
        points = params.get("points", [[0, 0, 0], [5, 5, 0], [10, 0, 0]])
        degree = int(params.get("degree", 3))
        created_id = str(rs.AddCurve(points, degree))

    else:
        raise ValueError(f"Unsupported geometry type: {geom_type}")

    Rhino.RhinoDoc.ActiveDoc.Views.Redraw()
    return {
        "geometry_type": geom_type,
        "object_id": created_id,
        "success": True
    }


def tool_run_grasshopper(args: Dict[str, Any]) -> Dict[str, Any]:
    """Executes a Grasshopper definition with dynamic input parameters."""
    if not IN_RHINO or not HAS_GH:
        return {"mock": True, "message": "Grasshopper not loaded or running outside Rhino."}

    def_path = args.get("definition_path")
    inputs = args.get("inputs", {})

    if not def_path or not os.path.exists(def_path):
        raise ValueError(f"Grasshopper definition file not found: {def_path}")

    # Load and execute via Grasshopper Document Server
    doc_server = gh.Instances.DocumentServer
    doc = doc_server.Open(def_path, False)
    if not doc:
        raise RuntimeError(f"Failed to parse Grasshopper definition: {def_path}")

    # Feed input parameters to named components
    updated_inputs = []
    for obj in doc.Objects:
        if hasattr(obj, "NickName") and obj.NickName in inputs:
            val = inputs[obj.NickName]
            if hasattr(obj, "CurrentValue"):
                obj.CurrentValue = val
                updated_inputs.append(obj.NickName)

    # Compute solution
    doc.NewSolution(True)

    return {
        "definition": def_path,
        "inputs_updated": updated_inputs,
        "status": "Solved successfully."
    }


def tool_capture_viewport(args: Dict[str, Any]) -> Dict[str, Any]:
    """Captures the active Rhino 3D viewport to a base64 encoded image."""
    if not IN_RHINO:
        return {"mock": True, "base64_image": None}

    w = int(args.get("width", 800))
    h = int(args.get("height", 600))
    active_view = Rhino.RhinoDoc.ActiveDoc.Views.ActiveView

    with tempfile.TemporaryDirectory() as tmpdir:
        temp_img = os.path.join(tmpdir, "rhino_viewport.jpg")
        bitmap = active_view.CaptureToBitmap(Rhino.Geometry.Size(w, h))
        bitmap.Save(temp_img)

        with open(temp_img, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")

        return {
            "format": "image/jpeg",
            "width": w,
            "height": h,
            "base64_image": encoded
        }


# ---------------------------------------------------------------------------
# Dispatch Table & Schemas
# ---------------------------------------------------------------------------

DISPATCH_TABLE = {
    "get_document_info": tool_get_document_info,
    "create_geometry": tool_create_geometry,
    "run_grasshopper": tool_run_grasshopper,
    "capture_viewport": tool_capture_viewport,
}

TOOL_SCHEMAS = [
    {
        "name": "get_document_info",
        "description": "Retrieves active document name, units, layers, and viewports from Rhino.",
        "inputSchema": {"type": "object", "properties": {}}
    },
    {
        "name": "create_geometry",
        "description": "Constructs 3D primitives (box, sphere, cylinder, NURBS curve) in Rhino.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "geometry_type": {"type": "string", "enum": ["box", "sphere", "cylinder", "nurbs_curve"]},
                "parameters": {"type": "object"}
            },
            "required": ["geometry_type"]
        }
    },
    {
        "name": "run_grasshopper",
        "description": "Executes a parametric Grasshopper definition with dynamic input parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "definition_path": {"type": "string"},
                "inputs": {"type": "object"}
            },
            "required": ["definition_path"]
        }
    },
    {
        "name": "capture_viewport",
        "description": "Captures the active Rhino 3D viewport into base64 image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "default": 800},
                "height": {"type": "integer", "default": 600}
            }
        }
    }
]


# ---------------------------------------------------------------------------
# HTTP JSON-RPC Server
# ---------------------------------------------------------------------------

class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class RhinoMCPHTTPHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(200)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({
                "status": "healthy",
                "product": PRODUCT_NAME,
                "in_rhino": IN_RHINO,
                "has_grasshopper": HAS_GH,
                "port": _actual_port
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path != "/mcp":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length)

        try:
            req = json.loads(post_data.decode("utf-8"))
        except Exception as e:
            self._send_json_rpc({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {str(e)}"}
            })
            return

        rpc_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})

        if method == "initialize":
            self._send_json_rpc({
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "rhino-mcp", "version": "1.0.0"},
                    "capabilities": {"tools": {}}
                }
            })

        elif method == "tools/list":
            self._send_json_rpc({
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {"tools": TOOL_SCHEMAS}
            })

        elif method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments", {})

            if tool_name not in DISPATCH_TABLE:
                self._send_json_rpc({
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Tool '{tool_name}' not implemented in Rhino MCP."}]
                    }
                })
                return

            handler = DISPATCH_TABLE[tool_name]
            try:
                res = handler(arguments)
                self._send_json_rpc({
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "result": {
                        "isError": False,
                        "content": [{"type": "text", "text": json.dumps(res, indent=2)}]
                    }
                })
            except Exception as e:
                err_msg = f"{str(e)}\n{traceback.format_exc()}"
                self._send_json_rpc({
                    "jsonrpc": "2.0",
                    "id": rpc_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Error in Rhino: {err_msg}"}]
                    }
                })
        else:
            self._send_json_rpc({
                "jsonrpc": "2.0",
                "id": rpc_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"}
            })

    def _send_json_rpc(self, resp_dict: Dict[str, Any]) -> None:
        body_bytes = json.dumps(resp_dict).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body_bytes)))
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body_bytes)


# ---------------------------------------------------------------------------
# Lifecycle Controls
# ---------------------------------------------------------------------------

def start_server(port: int = DEFAULT_PORT) -> int:
    """Starts the Rhino MCP server in a background daemon thread."""
    global _httpd, _server_thread, _actual_port

    if _httpd is not None:
        return _actual_port

    try:
        _httpd = ThreadedHTTPServer((SERVER_HOST, port), RhinoMCPHTTPHandler)
    except OSError:
        _httpd = ThreadedHTTPServer((SERVER_HOST, 0), RhinoMCPHTTPHandler)

    _actual_port = _httpd.server_address[1]
    _server_thread = threading.Thread(target=_httpd.serve_forever, daemon=True)
    _server_thread.start()

    register_with_fleet(_actual_port, os.getpid())

    msg = f"[RhinoMCPBridge] Server started on http://{SERVER_HOST}:{_actual_port}/mcp"
    print(msg)
    return _actual_port


def stop_server() -> None:
    """Shuts down the server and unregisters from the fleet registry."""
    global _httpd, _server_thread, _actual_port

    unregister_from_fleet()

    if _httpd:
        _httpd.shutdown()
        _httpd.server_close()
        _httpd = None
        _server_thread = None
        _actual_port = 0
        print("[RhinoMCPBridge] Server stopped cleanly.")


def is_server_running() -> bool:
    return _httpd is not None
