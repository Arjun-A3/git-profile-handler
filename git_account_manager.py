#!/usr/bin/env python3
"""
Git Account Manager
--------------------
A small GUI tool for switching between multiple Git identities (e.g. work vs
personal) based on which folder a repo lives in.

It works by writing `includeIf "gitdir:..."` blocks into your ~/.gitconfig,
each pointing at a small per-profile config file that sets user.name,
user.email, and (optionally) which SSH key to use via core.sshCommand.

All the config it manages lives inside clearly marked
"# BEGIN/END GIT-ACCOUNT-MANAGER" markers in ~/.gitconfig, so it won't touch
anything else you already have there.

Requires: python3-tk  (install with: sudo apt install python3-tk)
Run with: python3 git_account_manager.py
"""

import json
import os
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

CONFIG_DIR = os.path.expanduser("~/.config/git-account-manager")
STATE_FILE = os.path.join(CONFIG_DIR, "state.json")
PROFILE_CONFIG_DIR = os.path.join(CONFIG_DIR, "profiles")
GITCONFIG_PATH = os.path.expanduser("~/.gitconfig")
MARK_BEGIN = "# BEGIN GIT-ACCOUNT-MANAGER (do not edit inside this block by hand)"
MARK_END = "# END GIT-ACCOUNT-MANAGER"


def ensure_dirs():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(PROFILE_CONFIG_DIR, exist_ok=True)


def load_state():
    ensure_dirs()
    if not os.path.exists(STATE_FILE):
        return {"profiles": [], "rules": []}
    with open(STATE_FILE, "r") as f:
        return json.load(f)


def save_state(state):
    ensure_dirs()
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def profile_config_path(profile_name):
    safe = profile_name.replace("/", "_")
    return os.path.join(PROFILE_CONFIG_DIR, f"{safe}.gitconfig")


def write_profile_config(profile):
    lines = ["[user]"]
    lines.append(f'    name = {profile["git_name"]}')
    lines.append(f'    email = {profile["git_email"]}')
    if profile.get("ssh_key"):
        lines.append("[core]")
        key = profile["ssh_key"]
        lines.append(f'    sshCommand = ssh -i {key} -o IdentitiesOnly=yes')
    content = "\n".join(lines) + "\n"
    with open(profile_config_path(profile["name"]), "w") as f:
        f.write(content)


def sync_gitconfig(state):
    """Rewrite the managed block in ~/.gitconfig based on current rules."""
    profiles_by_name = {p["name"]: p for p in state["profiles"]}

    block_lines = [MARK_BEGIN]
    for rule in state["rules"]:
        profile = profiles_by_name.get(rule["profile"])
        if not profile:
            continue
        write_profile_config(profile)
        path = rule["path"]
        if not path.endswith("/"):
            path += "/"
        block_lines.append(f'[includeIf "gitdir:{path}"]')
        block_lines.append(f'    path = {profile_config_path(profile["name"])}')
    block_lines.append(MARK_END)
    managed_block = "\n".join(block_lines) + "\n"

    existing = ""
    if os.path.exists(GITCONFIG_PATH):
        with open(GITCONFIG_PATH, "r") as f:
            existing = f.read()

    if MARK_BEGIN in existing and MARK_END in existing:
        before = existing.split(MARK_BEGIN)[0]
        after = existing.split(MARK_END)[1]
        new_content = before.rstrip() + "\n\n" + managed_block + after.lstrip("\n")
    else:
        sep = "\n\n" if existing.strip() else ""
        new_content = existing.rstrip() + sep + managed_block

    with open(GITCONFIG_PATH, "w") as f:
        f.write(new_content)


def resolve_identity_for_path(path):
    """Ask git itself what identity applies in a given directory."""
    try:
        name = subprocess.run(
            ["git", "config", "user.name"], cwd=path,
            capture_output=True, text=True, timeout=5
        ).stdout.strip()
        email = subprocess.run(
            ["git", "config", "user.email"], cwd=path,
            capture_output=True, text=True, timeout=5
        ).stdout.strip()
        return name or "(not set)", email or "(not set)"
    except Exception as e:
        return f"error: {e}", ""


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Git Account Manager")
        self.geometry("640x480")
        self.state_data = load_state()

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self.profiles_tab = ttk.Frame(notebook)
        self.rules_tab = ttk.Frame(notebook)
        self.check_tab = ttk.Frame(notebook)

        notebook.add(self.profiles_tab, text="Profiles")
        notebook.add(self.rules_tab, text="Folder Rules")
        notebook.add(self.check_tab, text="Check a Repo")

        self._build_profiles_tab()
        self._build_rules_tab()
        self._build_check_tab()

    # ---------------- Profiles tab ----------------
    def _build_profiles_tab(self):
        frame = self.profiles_tab
        self.profile_list = tk.Listbox(frame, height=10)
        self.profile_list.pack(fill="x", padx=8, pady=8)
        self._refresh_profile_list()

        form = ttk.Frame(frame)
        form.pack(fill="x", padx=8, pady=4)

        self.p_name = tk.StringVar()
        self.p_git_name = tk.StringVar()
        self.p_git_email = tk.StringVar()
        self.p_ssh_key = tk.StringVar()

        for i, (label, var) in enumerate([
            ("Profile name (e.g. work):", self.p_name),
            ("Git user.name:", self.p_git_name),
            ("Git user.email:", self.p_git_email),
            ("SSH key path (optional):", self.p_ssh_key),
        ]):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(form, textvariable=var, width=45).grid(row=i, column=1, pady=2, sticky="we")

        ttk.Button(form, text="Browse key...", command=self._browse_key).grid(row=3, column=2, padx=4)

        btns = ttk.Frame(frame)
        btns.pack(fill="x", padx=8, pady=8)
        ttk.Button(btns, text="Add / Update Profile", command=self._save_profile).pack(side="left")
        ttk.Button(btns, text="Delete Selected", command=self._delete_profile).pack(side="left", padx=6)
        ttk.Button(btns, text="Test SSH Key", command=self._test_ssh).pack(side="left", padx=6)

        self.profile_list.bind("<<ListboxSelect>>", self._on_profile_select)

    def _refresh_profile_list(self):
        self.profile_list.delete(0, tk.END)
        for p in self.state_data["profiles"]:
            self.profile_list.insert(tk.END, f'{p["name"]}  <{p["git_email"]}>')

    def _browse_key(self):
        path = filedialog.askopenfilename(initialdir=os.path.expanduser("~/.ssh"), title="Select SSH private key")
        if path:
            self.p_ssh_key.set(path)

    def _save_profile(self):
        name = self.p_name.get().strip()
        email = self.p_git_email.get().strip()
        gname = self.p_git_name.get().strip()
        if not name or not email or not gname:
            messagebox.showerror("Missing info", "Profile name, git name, and email are required.")
            return
        profile = {
            "name": name,
            "git_name": gname,
            "git_email": email,
            "ssh_key": self.p_ssh_key.get().strip(),
        }
        profiles = self.state_data["profiles"]
        for i, p in enumerate(profiles):
            if p["name"] == name:
                profiles[i] = profile
                break
        else:
            profiles.append(profile)
        save_state(self.state_data)
        sync_gitconfig(self.state_data)
        self._refresh_profile_list()
        self._refresh_rule_profile_dropdown()
        messagebox.showinfo("Saved", f'Profile "{name}" saved.')

    def _delete_profile(self):
        sel = self.profile_list.curselection()
        if not sel:
            return
        profile = self.state_data["profiles"][sel[0]]
        if not messagebox.askyesno("Confirm", f'Delete profile "{profile["name"]}"? Rules using it will be removed too.'):
            return
        name = profile["name"]
        self.state_data["profiles"] = [p for p in self.state_data["profiles"] if p["name"] != name]
        self.state_data["rules"] = [r for r in self.state_data["rules"] if r["profile"] != name]
        cfg = profile_config_path(name)
        if os.path.exists(cfg):
            os.remove(cfg)
        save_state(self.state_data)
        sync_gitconfig(self.state_data)
        self._refresh_profile_list()
        self._refresh_rule_list()
        self._refresh_rule_profile_dropdown()

    def _on_profile_select(self, event):
        sel = self.profile_list.curselection()
        if not sel:
            return
        p = self.state_data["profiles"][sel[0]]
        self.p_name.set(p["name"])
        self.p_git_name.set(p["git_name"])
        self.p_git_email.set(p["git_email"])
        self.p_ssh_key.set(p.get("ssh_key", ""))

    def _test_ssh(self):
        key = self.p_ssh_key.get().strip()
        if not key:
            messagebox.showinfo("No key", "This profile has no SSH key set.")
            return
        host = "git@github.com"
        try:
            result = subprocess.run(
                ["ssh", "-i", key, "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=accept-new",
                 "-T", host],
                capture_output=True, text=True, timeout=10
            )
            output = (result.stdout + result.stderr).strip()
            messagebox.showinfo("SSH test result", output or "No output (connection attempt made).")
        except Exception as e:
            messagebox.showerror("SSH test failed", str(e))

    # ---------------- Rules tab ----------------
    def _build_rules_tab(self):
        frame = self.rules_tab
        ttk.Label(frame, text="Repos inside these folders will automatically use the linked profile.").pack(
            anchor="w", padx=8, pady=(8, 0))

        self.rule_list = tk.Listbox(frame, height=10)
        self.rule_list.pack(fill="x", padx=8, pady=8)
        self._refresh_rule_list()

        form = ttk.Frame(frame)
        form.pack(fill="x", padx=8, pady=4)

        self.r_path = tk.StringVar()
        self.r_profile = tk.StringVar()

        ttk.Label(form, text="Folder:").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.r_path, width=40).grid(row=0, column=1, sticky="we")
        ttk.Button(form, text="Browse...", command=self._browse_folder).grid(row=0, column=2, padx=4)

        ttk.Label(form, text="Profile:").grid(row=1, column=0, sticky="w", pady=6)
        self.rule_profile_dropdown = ttk.Combobox(form, textvariable=self.r_profile, state="readonly")
        self.rule_profile_dropdown.grid(row=1, column=1, sticky="we", pady=6)
        self._refresh_rule_profile_dropdown()

        btns = ttk.Frame(frame)
        btns.pack(fill="x", padx=8, pady=8)
        ttk.Button(btns, text="Add Rule", command=self._add_rule).pack(side="left")
        ttk.Button(btns, text="Delete Selected", command=self._delete_rule).pack(side="left", padx=6)

    def _browse_folder(self):
        path = filedialog.askdirectory(initialdir=os.path.expanduser("~"))
        if path:
            self.r_path.set(path)

    def _refresh_rule_profile_dropdown(self):
        names = [p["name"] for p in self.state_data["profiles"]]
        self.rule_profile_dropdown["values"] = names
        if names and not self.r_profile.get():
            self.r_profile.set(names[0])

    def _refresh_rule_list(self):
        self.rule_list.delete(0, tk.END)
        for r in self.state_data["rules"]:
            self.rule_list.insert(tk.END, f'{r["path"]}  ->  {r["profile"]}')

    def _add_rule(self):
        path = self.r_path.get().strip()
        profile = self.r_profile.get().strip()
        if not path or not profile:
            messagebox.showerror("Missing info", "Pick a folder and a profile.")
            return
        path = os.path.abspath(os.path.expanduser(path))
        self.state_data["rules"] = [r for r in self.state_data["rules"] if r["path"] != path]
        self.state_data["rules"].append({"path": path, "profile": profile})
        save_state(self.state_data)
        sync_gitconfig(self.state_data)
        self._refresh_rule_list()
        messagebox.showinfo("Saved", f'Repos under "{path}" will now use profile "{profile}".')

    def _delete_rule(self):
        sel = self.rule_list.curselection()
        if not sel:
            return
        del self.state_data["rules"][sel[0]]
        save_state(self.state_data)
        sync_gitconfig(self.state_data)
        self._refresh_rule_list()

    # ---------------- Check tab ----------------
    def _build_check_tab(self):
        frame = self.check_tab
        ttk.Label(frame, text="Pick a repo folder to see which identity Git will use there:").pack(
            anchor="w", padx=8, pady=8)

        row = ttk.Frame(frame)
        row.pack(fill="x", padx=8)
        self.c_path = tk.StringVar()
        ttk.Entry(row, textvariable=self.c_path, width=45).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=self._browse_check_folder).pack(side="left", padx=4)
        ttk.Button(row, text="Check", command=self._do_check).pack(side="left", padx=4)

        self.check_result = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.check_result, font=("Sans", 11)).pack(
            anchor="w", padx=8, pady=16)

    def _browse_check_folder(self):
        path = filedialog.askdirectory(initialdir=os.path.expanduser("~"))
        if path:
            self.c_path.set(path)

    def _do_check(self):
        path = self.c_path.get().strip()
        if not path or not os.path.isdir(path):
            messagebox.showerror("Invalid folder", "Pick a valid folder first.")
            return
        name, email = resolve_identity_for_path(path)
        self.check_result.set(f"Git identity for this folder:\n\nName:  {name}\nEmail: {email}")


if __name__ == "__main__":
    ensure_dirs()
    app = App()
    app.mainloop()
