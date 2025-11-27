"""Minimal MCP server config editor for Windows (Tkinter).

Allows viewing, adding, editing, enabling/disabling, and removing MCP servers
from `claude_desktop_config.json` without pulling in heavy dependencies.
"""

from __future__ import annotations

import json
import shutil
import tkinter as tk
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, Iterable, List, Optional, Tuple

CONFIG_FILENAME = "claude_desktop_config.json"
DISABLED_KEY = "mcpServersDisabled"


def load_config(path: Path) -> OrderedDict:
    """Load JSON config preserving field order."""
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh, object_pairs_hook=OrderedDict)


def save_config(path: Path, data: OrderedDict) -> None:
    """Write JSON with indentation and stable ordering."""
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def make_backup(path: Path) -> Path:
    """Create a timestamped backup beside the original file."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = path.with_suffix(path.suffix + f".bak-{stamp}")
    shutil.copy2(path, backup_path)
    return backup_path


def parse_args(text: str) -> List[str]:
    """Parse args from multiline text, one arg per line."""
    args: List[str] = []
    for line in text.splitlines():
        cleaned = line.strip()
        if cleaned:
            args.append(cleaned)
    return args


def parse_env(text: str) -> OrderedDict:
    """Parse env lines in KEY=VALUE format."""
    env: OrderedDict[str, str] = OrderedDict()
    for idx, line in enumerate(text.splitlines(), start=1):
        cleaned = line.strip()
        if not cleaned:
            continue
        if "=" not in cleaned:
            raise ValueError(f"Env line {idx} is missing '='")
        key, value = cleaned.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Env line {idx} has an empty key")
        env[key] = value.strip()
    return env


class MCPManager(tk.Tk):
    def __init__(self, config_path: Path):
        super().__init__()
        self.title("MCP Server Manager")
        self.geometry("1000x600")

        self.config_path = config_path
        self.raw_config: OrderedDict = OrderedDict()
        self.servers_enabled: OrderedDict[str, OrderedDict] = OrderedDict()
        self.servers_disabled: OrderedDict[str, OrderedDict] = OrderedDict()
        self.list_mapping: List[Tuple[str, bool]] = []
        self.selected_name: Optional[str] = None
        self.selected_enabled: bool = True

        self.status_var = tk.StringVar(value="")
        self.path_var = tk.StringVar(value=str(self.config_path))
        self.name_var = tk.StringVar()
        self.command_var = tk.StringVar()
        self.enabled_var = tk.BooleanVar(value=True)

        self._build_ui()
        self._load_and_render()

    # UI ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        container = ttk.Frame(self, padding=12)
        container.grid(row=0, column=0, sticky="nsew")
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=2)
        container.rowconfigure(1, weight=1)

        # Config path row
        path_frame = ttk.Frame(container)
        path_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        path_frame.columnconfigure(1, weight=1)

        ttk.Label(path_frame, text="Config file:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.path_entry = ttk.Entry(path_frame, textvariable=self.path_var)
        self.path_entry.grid(row=0, column=1, sticky="ew")
        ttk.Button(path_frame, text="Browse...", command=self._browse_config).grid(row=0, column=2, padx=6)
        ttk.Button(path_frame, text="Reload", command=self._load_and_render).grid(row=0, column=3)

        # Left: server list
        list_frame = ttk.Frame(container, padding=(0, 0, 10, 0))
        list_frame.grid(row=1, column=0, sticky="nsew")
        list_frame.rowconfigure(1, weight=1)
        list_frame.columnconfigure(0, weight=1)

        ttk.Label(list_frame, text="Servers").grid(row=0, column=0, sticky="w")

        listbox_frame = ttk.Frame(list_frame)
        listbox_frame.grid(row=1, column=0, sticky="nsew")
        listbox_frame.columnconfigure(0, weight=1)
        listbox_frame.rowconfigure(0, weight=1)

        self.server_list = tk.Listbox(listbox_frame, height=20, exportselection=False)
        self.server_list.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(listbox_frame, orient="vertical", command=self.server_list.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.server_list.config(yscrollcommand=scrollbar.set)
        self.server_list.bind("<<ListboxSelect>>", self._on_select)

        btn_frame = ttk.Frame(list_frame)
        btn_frame.grid(row=2, column=0, pady=8, sticky="ew")
        btn_frame.columnconfigure((0, 1, 2), weight=1)
        ttk.Button(btn_frame, text="New", command=self._clear_form).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(btn_frame, text="Toggle Enabled", command=self._toggle_selected).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(btn_frame, text="Delete", command=self._delete_server).grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(6, 0))
        ttk.Button(btn_frame, text="Save to File", command=self._save_to_disk).grid(row=1, column=1, sticky="ew", padx=6, pady=(6, 0))

        # Right: form
        form = ttk.Frame(container)
        form.grid(row=1, column=1, sticky="nsew")
        for i in range(4):
            form.rowconfigure(i, weight=0)
        form.rowconfigure(4, weight=1)
        form.columnconfigure(1, weight=1)

        name_row = ttk.Frame(form)
        name_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=2)
        name_row.columnconfigure(1, weight=1)
        ttk.Label(name_row, text="Name").grid(row=0, column=0, sticky="w", padx=(0, 6))
        name_entry = ttk.Entry(name_row, textvariable=self.name_var)
        name_entry.grid(row=0, column=1, sticky="ew")
        ttk.Checkbutton(name_row, text="Enabled", variable=self.enabled_var).grid(row=0, column=2, padx=(8, 0))

        ttk.Label(form, text="Command").grid(row=1, column=0, sticky="w", padx=(0, 6))
        cmd_entry = ttk.Entry(form, textvariable=self.command_var)
        cmd_entry.grid(row=1, column=1, sticky="ew", pady=2)

        ttk.Label(form, text="Args (one per line)").grid(row=2, column=0, sticky="nw", padx=(0, 6))
        self.args_text = tk.Text(form, height=5, width=40)
        self.args_text.grid(row=2, column=1, sticky="nsew", pady=2)

        ttk.Label(form, text="Env (KEY=VALUE per line)").grid(row=3, column=0, sticky="nw", padx=(0, 6))
        self.env_text = tk.Text(form, height=8, width=40)
        self.env_text.grid(row=3, column=1, sticky="nsew", pady=2)

        action_frame = ttk.Frame(form)
        action_frame.grid(row=4, column=1, sticky="e", pady=(8, 0))
        ttk.Button(action_frame, text="Save / Update", command=self._save_form).grid(row=0, column=0, padx=(0, 6))
        ttk.Button(action_frame, text="Open Folder", command=self._open_folder).grid(row=0, column=1)

        status_frame = ttk.Frame(container)
        status_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        status_frame.columnconfigure(0, weight=1)
        self.status_label = ttk.Label(status_frame, textvariable=self.status_var, foreground="gray25")
        self.status_label.grid(row=0, column=0, sticky="w")

    # Data ops ------------------------------------------------------------ #
    def _load_and_render(self) -> None:
        try:
            path = Path(self.path_var.get()).expanduser()
            if not path.exists():
                raise FileNotFoundError(f"Config not found: {path}")
            self.config_path = path
            self.raw_config = load_config(path)
            servers = self.raw_config.get("mcpServers", {})
            disabled = self.raw_config.get(DISABLED_KEY, {})
            if not isinstance(servers, dict):
                raise ValueError("`mcpServers` must be an object in the JSON")
            if disabled and not isinstance(disabled, dict):
                raise ValueError(f"`{DISABLED_KEY}` must be an object in the JSON when present")
            self.servers_enabled = OrderedDict(servers)
            self.servers_disabled = OrderedDict(disabled)
            self._refresh_list()
            self._clear_form()
            self._set_status(
                f"Loaded {len(self.servers_enabled)} enabled / {len(self.servers_disabled)} disabled from {path.name}"
            )
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Load failed: {exc}", error=True)
            messagebox.showerror("Load failed", str(exc))

    def _refresh_list(self) -> None:
        self.server_list.delete(0, tk.END)
        self.list_mapping = []
        for name in self.servers_enabled.keys():
            self.server_list.insert(tk.END, f"[on] {name}")
            self.list_mapping.append((name, True))
        for name in self.servers_disabled.keys():
            self.server_list.insert(tk.END, f"[off] {name}")
            self.list_mapping.append((name, False))

    def _on_select(self, event: tk.Event) -> None:  # noqa: ARG002
        if not self.server_list.curselection():
            return
        idx = self.server_list.curselection()[0]
        if idx >= len(self.list_mapping):
            return
        name, is_enabled = self.list_mapping[idx]
        self.selected_name = name
        self.selected_enabled = is_enabled
        data = (self.servers_enabled if is_enabled else self.servers_disabled).get(name, {})
        self.name_var.set(name)
        self.enabled_var.set(is_enabled)
        self.command_var.set(data.get("command", ""))
        self._set_text(self.args_text, "\n".join(data.get("args", [])))
        env_lines = []
        for key, value in data.get("env", {}).items():
            env_lines.append(f"{key}={value}")
        self._set_text(self.env_text, "\n".join(env_lines))
        self._set_status(f"Selected {name} [{'enabled' if is_enabled else 'disabled'}]")

    def _clear_form(self) -> None:
        self.selected_name = None
        self.selected_enabled = True
        self.server_list.selection_clear(0, tk.END)
        self.name_var.set("")
        self.command_var.set("")
        self.enabled_var.set(True)
        self._set_text(self.args_text, "")
        self._set_text(self.env_text, "")
        self._set_status("Ready to add a server")

    def _delete_server(self) -> None:
        if not self.server_list.curselection():
            messagebox.showinfo("Delete", "Select a server to delete.")
            return
        idx = self.server_list.curselection()[0]
        if idx >= len(self.list_mapping):
            return
        name, is_enabled = self.list_mapping[idx]
        if not messagebox.askyesno("Delete server", f"Remove '{name}' from the list?"):
            return
        target = self.servers_enabled if is_enabled else self.servers_disabled
        target.pop(name, None)
        self._refresh_list()
        self._clear_form()
        self._set_status(f"Deleted {name}")

    def _toggle_selected(self) -> None:
        if not self.server_list.curselection():
            messagebox.showinfo("Toggle", "Select a server to enable/disable.")
            return
        idx = self.server_list.curselection()[0]
        if idx >= len(self.list_mapping):
            return
        name, is_enabled = self.list_mapping[idx]
        source = self.servers_enabled if is_enabled else self.servers_disabled
        target = self.servers_disabled if is_enabled else self.servers_enabled
        data = source.pop(name, None)
        if data is None:
            return
        target[name] = data
        self._refresh_list()
        self._select_name(name, enabled=not is_enabled)
        self._set_status(f"{'Disabled' if is_enabled else 'Enabled'} {name}")

    def _save_form(self) -> None:
        name = self.name_var.get().strip()
        command = self.command_var.get().strip()
        args = parse_args(self.args_text.get("1.0", "end"))
        env_text = self.env_text.get("1.0", "end")

        if not name:
            messagebox.showerror("Validation", "Name is required.")
            return
        if not command:
            messagebox.showerror("Validation", "Command is required.")
            return

        try:
            env = parse_env(env_text)
        except ValueError as exc:
            messagebox.showerror("Validation", str(exc))
            return

        target_enabled = self.enabled_var.get()

        if name in self.servers_enabled:
            if not (self.selected_name == name and self.selected_enabled):
                messagebox.showerror("Validation", f"A server named '{name}' already exists (enabled).")
                return
        if name in self.servers_disabled:
            if not (self.selected_name == name and not self.selected_enabled):
                messagebox.showerror("Validation", f"A server named '{name}' already exists (disabled).")
                return

        if self.selected_name is not None:
            source_dict = self.servers_enabled if self.selected_enabled else self.servers_disabled
            existing: Dict = source_dict.get(self.selected_name, {})
        else:
            source_dict = None
            existing = {}

        extras = OrderedDict((k, v) for k, v in existing.items() if k not in {"command", "args", "env"})

        new_data: OrderedDict = OrderedDict()
        new_data.update(extras)
        new_data["command"] = command
        new_data["args"] = args
        if env:
            new_data["env"] = env
        elif "env" in new_data:
            new_data.pop("env", None)

        if self.selected_name and source_dict:
            source_dict.pop(self.selected_name, None)

        dest = self.servers_enabled if target_enabled else self.servers_disabled
        dest[name] = new_data
        self._refresh_list()
        self._select_name(name, enabled=target_enabled)
        self.enabled_var.set(target_enabled)
        self._set_status(f"Saved changes for {name} ({'enabled' if target_enabled else 'disabled'})")

    def _select_name(self, name: str, *, enabled: bool = True) -> None:
        for idx in range(self.server_list.size()):
            if idx < len(self.list_mapping) and self.list_mapping[idx] == (name, enabled):
                self.server_list.selection_clear(0, tk.END)
                self.server_list.selection_set(idx)
                self.server_list.activate(idx)
                self.selected_name = name
                self.selected_enabled = enabled
                break

    def _save_to_disk(self) -> None:
        try:
            if not self.config_path.exists():
                raise FileNotFoundError(f"Config not found: {self.config_path}")
            backup_path = make_backup(self.config_path)
            merged = OrderedDict(self.raw_config)
            merged["mcpServers"] = OrderedDict(self.servers_enabled)
            if self.servers_disabled:
                merged[DISABLED_KEY] = OrderedDict(self.servers_disabled)
            elif DISABLED_KEY in merged:
                merged.pop(DISABLED_KEY, None)
            save_config(self.config_path, merged)
            self.raw_config = merged
            self._set_status(f"Saved. Backup at {backup_path.name}")
            messagebox.showinfo("Saved", f"Config updated.\nBackup: {backup_path.name}")
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Save failed: {exc}", error=True)
            messagebox.showerror("Save failed", str(exc))

    # Helpers ------------------------------------------------------------- #
    def _set_text(self, widget: tk.Text, value: str) -> None:
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, value)

    def _set_status(self, msg: str, *, error: bool = False) -> None:
        self.status_var.set(msg)
        self.status_label.configure(foreground="firebrick" if error else "gray25")

    def _browse_config(self) -> None:
        path = filedialog.askopenfilename(
            title="Select claude_desktop_config.json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialdir=str(Path(self.path_var.get()).expanduser().parent),
        )
        if not path:
            return
        self.path_var.set(path)
        self._load_and_render()

    def _open_folder(self) -> None:
        folder = Path(self.path_var.get()).expanduser().parent
        if folder.exists():
            try:
                folder_str = str(folder.resolve())
                # os.startfile is Windows-only and avoids extra deps
                import os

                os.startfile(folder_str)  # type: ignore[attr-defined]
            except Exception as exc:  # noqa: BLE001
                self._set_status(f"Could not open folder: {exc}", error=True)


def main() -> None:
    app = MCPManager(config_path=Path(__file__).with_name(CONFIG_FILENAME))
    app.mainloop()


if __name__ == "__main__":
    main()
