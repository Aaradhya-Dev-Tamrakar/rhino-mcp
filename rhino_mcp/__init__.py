"""
Rhinoceros 3D & Grasshopper MCP Bridge
======================================
Universal Model Context Protocol (MCP) Bridge for Rhinoceros 3D and Grasshopper.
Enables AI assistants to construct NURBS geometry, evaluate Grasshopper definitions, and query scenes.
"""

from .bridge import start_server, stop_server, is_server_running

__version__ = "1.0.0"
__author__ = "Aaradhya Dev Tamrakar"
