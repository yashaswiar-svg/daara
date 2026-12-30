"""Point a stdio MCP client to this absolute file path."""
from studio.tools import mcp

if __name__ == "__main__":
    mcp.run(transport="stdio")
