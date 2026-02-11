# RepoRookie

A small interactive CLI to list and delete repositories you own on GitHub. RepoRookie provides a safe, scriptable command-line interface with colorized output and non-interactive modes for automation.

Quick start — 3 steps

1. Install prerequisites:
   ```sh
   python3 -m pip install requests
   # optional: for colored output
   python3 -m pip install rich
   ```
2. Set your GitHub token (with repo/delete permissions):
   ```sh
   export GITHUB_TOKEN=ghp_...
   ```
3. Run RepoRookie and follow the prompts (or use `--list-only` to check first):
   ```sh
   python3 reporookie.py
   ```

Features

- List repositories by type: forked, private, public, or all
- Interactive selection (indices, ranges, comma-separated names or indices)
- Non-interactive selection with `--select` (e.g. `1,3-5` or `all`)
- Quick-delete option (skip per-repo typing confirmations)
- `--force` to skip all confirmations

Additional features

- Colored CLI output (uses `rich` if available). Install with: `pip install rich`
- Quick pattern selection: use `--match <pattern>` to auto-select repositories whose name/full_name contains the pattern (case-insensitive)
- Preset selection: `--preset cathy` will auto-select repositories that match the substring "cathy"

Prerequisites

- Python 3.8+
- `requests` package (`pip install requests`)
- A GitHub token with appropriate permissions (see below)

Token permissions

- Classic PAT: grant `repo` scope to delete repos you own (includes private repos)
- Fine‑grained PAT: grant repository `Administration` / "Delete repository" permission for the repos you want to manage
- To check token scopes:
  ```sh
  curl -I -H "Authorization: token $TOKEN" https://api.github.com/user
  # Look for the X-OAuth-Scopes header in the response
  ```

Usage

Interactive (recommended):

1. Set your token in the environment:

```sh
export GITHUB_TOKEN=ghp_...
python3 reporookie.py
```

Follow prompts to choose repo type, pick indices or names, and confirm deletion. When prompted you can choose to "Skip per-repo exact-name confirmations and delete faster?" to speed up deletion.

Non-interactive examples:

- List public repos:

  ```sh
  python3 reporookie.py -t public --list-only
  ```

- Delete repos 1, 3–5 without prompts:

  ```sh
  python3 reporookie.py -t public --select "1,3-5" --force --token <TOKEN>
  ```

- Auto-select repositories containing 'cathy' and delete them (interactive confirmation):

  ```sh
  python3 reporookie.py --preset cathy
  ```

- Auto-select by pattern and delete immediately:
  ```sh
  python3 reporookie.py -m "cathy" --force --token <TOKEN>
  ```

Interactive behavior

- Stepwise deletion: in interactive mode (default) RepoRookie shows the list and lets you pick repository(ies) to delete. After each deletion you'll be asked whether you want to delete another, and the list is refreshed to reflect changes.
- Single-delete mode: use `--single` to force a single-repository prompt (only one index/name allowed per prompt). This is useful when you want to review each repository one at a time.

Notes and safety

- Deleting repositories is irreversible. Use `--list-only` and/or run a dry-run (not implemented) to verify selections before deleting.
- The script prints a short summary of deleted and failed/skipped repos.

Contributing
If you want additional features (dry-run, logging to file, TUI selection with checkboxes), open an issue or submit a patch.

Note: `rich` is optional; if not installed the CLI will fall back to plain text output. Install with `pip install rich` to enable colors.
