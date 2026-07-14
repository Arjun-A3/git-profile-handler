# Git Account Manager

Problem this solves : managing multiple git accounts in a same system.

A small GUI for switching Git identities (e.g. **work** vs **personal**) automatically based on which folder a repo lives in — built for the exact "one laptop, two Git accounts" scenario.

## How it works

- You create **profiles** (name, email, optional SSH key).
- You create **rules** mapping a folder (e.g. `~/work`, `~/personal`) to a profile.
- The app writes `includeIf "gitdir:..."` blocks into `~/.gitconfig` for you — so any repo inside a mapped folder automatically uses the right `user.name` / `user.email`, and optionally the right SSH key (via `core.sshCommand`), with **no manual switching**.
- Everything it writes lives inside a clearly marked block in `~/.gitconfig` (`# BEGIN/END GIT-ACCOUNT-MANAGER`), so it won't touch any of your existing Git config.

## Setup

```bash
sudo apt install python3-tk   # if not already installed
python3 git_account_manager.py
```

## Usage

1. **Profiles tab** — add a profile for each identity (e.g. "work" with your work email, "personal" with your personal email). Optionally attach an SSH private key per profile.
2. **Folder Rules tab** — map `~/work` → "work" profile, `~/personal` → "personal" profile.
3. **Check a Repo tab** — pick any folder to confirm which identity Git will use there.

From then on, just `cd` into the right folder and commit as normal — the identity switches itself.

## Notes

- If you use SSH keys per profile, you can clone with the normal `git@github.com:...` URL — no need for SSH host aliases, since `core.sshCommand` handles key selection per-repo.
- Deleting a profile also removes any rules that used it.
- State is stored in `~/.config/git-account-manager/`.
