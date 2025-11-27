# MCP Manager (Tkinter)

Minimal Windows-friendly GUI to edit `claude_desktop_config.json` for Claude Desktop.

## Features
- Load existing MCP servers from `mcpServers` and `mcpServersDisabled`.
- Add, edit, rename, delete servers; set command, args, env.
- Enable/disable servers (moves between `mcpServers` and `mcpServersDisabled`).
- Save with a timestamped backup alongside the config.

## Run
```bash
python mcp_manager.py
```

By default it looks for `claude_desktop_config.json` next to the script; use Browse to point at another config. Save writes the file and creates a `.bak-YYYYMMDD-HHMMSS` backup.
