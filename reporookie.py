#!/usr/bin/env python3
"""
RepoRookie — interactive CLI to list and delete repositories you own on GitHub.

Usage:
  - Set the environment variable GITHUB_TOKEN with a token that has 'repo' scope, or the script will prompt for one.
  - Run the script and it will list your repositories, then ask which to delete.

Safety:
  - For each repo chosen to delete you will be asked to confirm by typing the repo name exactly.
  - Use --yes to skip the per-repo typing confirmation (still asks a single final confirmation).
"""

__version__ = "0.1"

import os
import sys
import argparse
import getpass
import re
from typing import List, Dict

try:
    import requests
except Exception:
    print("The 'requests' package is required. Install it with: pip install requests")
    sys.exit(1)

GITHUB_API = "https://api.github.com"


def get_token(cli_token: str = None) -> str:
    token = cli_token or os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()
    # prompt securely
    token = getpass.getpass("GitHub token (input hidden): ")
    if not token:
        print("A GitHub token is required. Create one with 'repo' scope and set GITHUB_TOKEN.")
        sys.exit(1)
    return token.strip()


def github_session(token: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"})
    return s


def get_authenticated_user(session: requests.Session) -> str:
    r = session.get(f"{GITHUB_API}/user")
    if r.status_code != 200:
        print(f"Failed to get authenticated user: {r.status_code} {r.text}")
        sys.exit(1)
    return r.json().get("login")


def list_repos(session: requests.Session, username: str, repo_type: str) -> List[Dict]:
    """List repositories owned by the authenticated user filtered by repo_type.
    repo_type: 'forked', 'private', 'public', or 'all'
    """
    repos = []
    url = f"{GITHUB_API}/user/repos"
    params = {"per_page": 100, "type": "owner", "sort": "full_name"}
    while url:
        r = session.get(url, params=params)
        if r.status_code != 200:
            print(f"Failed to fetch repos: {r.status_code} {r.text}")
            sys.exit(1)
        page = r.json()
        for repo in page:
            if repo.get("owner", {}).get("login") != username:
                # only consider repos owned by the authenticated user
                continue
            if repo_type == 'forked' and repo.get('fork'):
                repos.append(repo)
            elif repo_type == 'private' and repo.get('private'):
                repos.append(repo)
            elif repo_type == 'public' and not repo.get('private'):
                repos.append(repo)
            elif repo_type == 'all':
                repos.append(repo)
        url = None
        if 'next' in r.links:
            url = r.links['next']['url']
            params = None
    return repos


try:
    from rich.console import Console
    from rich.theme import Theme
    RICH_AVAILABLE = True
    theme = Theme({
        "index": "cyan",
        "repo": "bold",
        "private": "red",
        "public": "green",
        "fork": "magenta",
        "highlight": "yellow"
    })
    console = Console(theme=theme)
except Exception:
    RICH_AVAILABLE = False
    console = None


def _print(msg: str):
    if RICH_AVAILABLE and console:
        console.print(msg)
    else:
        print(msg)


def print_repos(repos: List[Dict], repo_type: str, highlight: str = None):
    if not repos:
        _print(f"No {repo_type} repositories found.")
        return
    _print(f"{repo_type.capitalize()} repositories ({len(repos)}):")
    for i, r in enumerate(repos, 1):
        name = r.get("name")
        full_name = r.get("full_name")
        visibility = 'private' if r.get('private') else 'public'
        parent = r.get("parent", {}).get("full_name") if r.get("parent") else None
        extra = []
        if parent:
            extra.append(f"fork of {parent}")
        extra.append(visibility)
        desc = f" ({', '.join(extra)})" if extra else ""
        # Highlight if pattern matches
        is_highlight = False
        if highlight:
            if highlight.lower() in name.lower() or highlight.lower() in full_name.lower():
                is_highlight = True
        if RICH_AVAILABLE and console:
            idx = f"[index]{i}[/index]"
            repo_style = "highlight" if is_highlight else "repo"
            console.print(f"{idx}. [{repo_style}]{full_name}[/{repo_style}]{desc}")
        else:
            marker = "* " if is_highlight else "  "
            print(f"{i}. {full_name}{desc}{' [fork]' if parent else ''}")


def confirm(prompt: str) -> bool:
    ans = input(prompt + " [y/N]: ")
    return ans.strip().lower() in ("y", "yes")


def delete_repo(session: requests.Session, owner: str, repo: str) -> bool:
    url = f"{GITHUB_API}/repos/{owner}/{repo}"
    r = session.delete(url)
    if r.status_code == 204:
        return True
    print(f"Failed to delete {owner}/{repo}: {r.status_code} {r.text}")
    return False


def parse_selection(selection: str, total: int) -> List[int]:
    selection = selection.strip().lower()
    if selection in ("all", "a"):
        return list(range(1, total + 1))
    parts = []
    for part in selection.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            lo, hi = part.split('-', 1)
            lo = int(lo); hi = int(hi)
            parts.extend(range(lo, hi+1))
        else:
            parts.append(int(part))
    # filter valid
    return sorted([p for p in set(parts) if 1 <= p <= total])


def resolve_selection(selection: str, repos: List[Dict]) -> List[int]:
    """Resolve a selection string to list indices (1-based) for the given repos.

    Supported formats:
      - numbers and ranges: "1,3-5"
      - "all" or "a"
      - repository names (short) or full names, comma separated: "repo1,owner/repo2"
      - partial name matches (case-insensitive) if exact match not found
    Raises ValueError when a name cannot be resolved.
    """
    total = len(repos)
    s = selection.strip()
    if s.lower() in ("all", "a"):
        return list(range(1, total + 1))
    parts = [p.strip() for p in s.split(',') if p.strip()]
    indices = []
    for part in parts:
        # range
        m = re.match(r'^(\d+)-(\d+)$', part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            indices.extend(range(max(1, lo), min(hi, total) + 1))
            continue
        # single number
        if part.isdigit():
            idx = int(part)
            if 1 <= idx <= total:
                indices.append(idx)
            continue
        # otherwise treat as name/full_name (exact first)
        exact_matches = [i + 1 for i, r in enumerate(repos) if r.get('name') == part or r.get('full_name') == part]
        if exact_matches:
            indices.extend(exact_matches)
            continue
        # suffix match (owner/name) or partial case-insensitive
        suffix_matches = [i + 1 for i, r in enumerate(repos) if r.get('full_name', '').endswith('/' + part)]
        if suffix_matches:
            indices.extend(suffix_matches)
            continue
        partial_matches = [i + 1 for i, r in enumerate(repos) if part.lower() in r.get('name', '').lower() or part.lower() in r.get('full_name', '').lower()]
        if partial_matches:
            indices.extend(partial_matches)
            continue
        raise ValueError(f"No repository matches '{part}'")
    # dedupe and filter
    return sorted([i for i in dict.fromkeys(indices) if 1 <= i <= total])


def main():
    parser = argparse.ArgumentParser(prog="reporookie", description="RepoRookie — List and delete your GitHub repositories")
    parser.add_argument("--token", help="GitHub token (optional; otherwise reads GITHUB_TOKEN env or prompts)")
    parser.add_argument("--yes", "-y", action="store_true", help="Skip per-repo exact-name typing confirmation (still asks a final confirmation)")
    parser.add_argument("--list-only", "-l", action="store_true", help="Only list repos and exit")
    parser.add_argument("--type", "-t", choices=["forked", "private", "public", "all"], help="Type of repositories to show/manage: forked, private, public, or all")
    parser.add_argument("--force", "-f", action="store_true", help="Skip all confirmations and proceed with deletions (use with caution)")
    parser.add_argument("--select", help="Non-interactive selection string for repos to delete, e.g. '1,3-5' or 'all'. If omitted the script will prompt.")
    parser.add_argument("--match", "-m", help="Auto-select repositories whose name or full_name contains this case-insensitive substring (e.g. 'cathy')")
    parser.add_argument("--preset", choices=["cathy"], help="Predefined selection presets (e.g. 'cathy' selects repos matching 'cathy')")
    parser.add_argument("--single", action="store_true", help="Interactive single-delete mode: accept only one repo per prompt")
    args = parser.parse_args()

    token = get_token(args.token)
    session = github_session(token)
    username = get_authenticated_user(session)

    repo_type = args.type
    if not repo_type:
        print("Select repository type to operate on:")
        print("  1) forked")
        print("  2) private")
        print("  3) public")
        print("  4) all")
        choice = input("Choose [1-4] (default 1): ").strip() or "1"
        mapping = {"1": "forked", "2": "private", "3": "public", "4": "all"}
        repo_type = mapping.get(choice, "forked")

    repos = list_repos(session, username, repo_type)
    # determine highlight pattern from preset or explicit match
    highlight = None
    if args.preset:
        if args.preset == 'cathy':
            highlight = 'cathy'
    if args.match:
        highlight = args.match
    print_repos(repos, repo_type, highlight=highlight)
    if not repos:
        return

    if args.list_only:
        return

    total = len(repos)

    successes = []
    failures = []

    # Whether per-repo exact-name typing is required
    per_repo_required = not (args.yes or args.force)
    auto_confirm = False
    # Offer an interactive quick-delete option (skip per-repo exact-name typing) when in interactive mode
    if per_repo_required and not args.select and not highlight:
        ans = input("Skip per-repo exact-name confirmations and delete faster? [y/N]: ")
        if ans.strip().lower() in ("y", "yes"):
            per_repo_required = False
            auto_confirm = True

    # --select (explicit) takes precedence
    if args.select:
        try:
            indices = resolve_selection(args.select, repos)
        except Exception:
            _print("Invalid --select string or no matching repositories.")
            return
        if not indices:
            print("No repositories selected. Exiting.")
            return

        # Enforce --single validation for non-interactive selection
        if args.single and len(indices) > 1:
            _print("--single mode requires selecting exactly one repository when using --select.")
            return

        print("Selected repositories:")
        for i in indices:
            r = repos[i-1]
            print(f" - {r.get('full_name')}")

        # Final confirmation unless forced or yes flags are set
        if not (args.yes or args.force):
            if not confirm("Are you sure you want to proceed with deletion of the selected repositories?"):
                print("Aborted.")
                return

        # Process selected indices sequentially, asking whether to continue to the next
        for idx_pos, i in enumerate(indices):
            r = repos[i-1]
            owner = r.get('owner', {}).get('login')
            name = r.get('name')
            full = r.get('full_name')

            if per_repo_required:
                resp = input(f"Type '{name}' to confirm deletion of {full}, or press Enter to skip: ")
                if resp.strip() != name:
                    print(f"Skipping {full}")
                    failures.append(full)
                    continue
            elif auto_confirm:
                print(f"Auto-confirming {full}")

            print(f"Deleting {full}...")
            ok = delete_repo(session, owner, name)
            if ok:
                print(f"Deleted {full}")
                successes.append(full)
            else:
                failures.append(full)

            # If there are more selected repos, ask whether to continue
            if idx_pos != len(indices) - 1 and not (args.force):
                cont = input("Proceed to the next selected repository? [Y/n]: ")
                if cont.strip().lower() not in ("", "y", "yes"):
                    print("Stopping further deletions.")
                    break

    # --preset or --match automatically select matching repos when --select is not provided
    elif highlight:
        pattern = highlight.lower()
        indices = [i + 1 for i, r in enumerate(repos) if pattern in r.get('name', '').lower() or pattern in r.get('full_name', '').lower()]
        if not indices:
            _print(f"No repositories match pattern '{pattern}'.")
            return

        print("Selected repositories:")
        for i in indices:
            r = repos[i-1]
            print(f" - {r.get('full_name')}")

        if not (args.yes or args.force):
            if not confirm("Are you sure you want to proceed with deletion of the selected repositories?"):
                print("Aborted.")
                return

        for idx_pos, i in enumerate(indices):
            r = repos[i-1]
            owner = r.get('owner', {}).get('login')
            name = r.get('name')
            full = r.get('full_name')

            if per_repo_required:
                resp = input(f"Type '{name}' to confirm deletion of {full}, or press Enter to skip: ")
                if resp.strip() != name:
                    print(f"Skipping {full}")
                    failures.append(full)
                    continue
            elif auto_confirm:
                print(f"Auto-confirming {full}")

            print(f"Deleting {full}...")
            ok = delete_repo(session, owner, name)
            if ok:
                print(f"Deleted {full}")
                successes.append(full)
            else:
                failures.append(full)

            if idx_pos != len(indices) - 1 and not (args.force):
                cont = input("Proceed to the next selected repository? [Y/n]: ")
                if cont.strip().lower() not in ("", "y", "yes"):
                    print("Stopping further deletions.")
                    break

    else:
        # Interactive, stepwise deletion: delete one repo at a time and then ask which one next
        while True:
            if not repos:
                print("No repositories remaining. Exiting.")
                break
            print_repos(repos, repo_type, highlight=highlight)
            prompt = "Enter an index, name, or range to delete (or 'q' to quit): "
            if args.single:
                prompt = "Enter an index or name to delete (single selection) (or 'q' to quit): "
            selection = input(prompt)
            if not selection or selection.strip().lower() in ("q", "quit", "exit"):
                print("Exiting interactive deletion.")
                break
            try:
                indices = resolve_selection(selection, repos)
            except Exception as e:
                _print("Invalid selection or no matching repositories.")
                continue
            if not indices:
                _print("No repositories selected.")
                continue

            # Enforce single selection in --single mode
            if args.single and len(indices) > 1:
                _print("Single-delete mode: please select only one repository at a time.")
                continue

            # If 'all' chosen, confirm and expand to all indices
            if selection.strip().lower() in ("all", "a"):
                if not (args.yes or args.force):
                    if not confirm("Are you sure you want to delete ALL listed repositories? This cannot be undone."):
                        continue
                indices = list(range(1, len(repos) + 1))

            # Process each chosen repo (typically one), updating the repos list as we go
            # Note: we resolve by name each iteration to avoid index shifting issues
            for idx in indices:
                # Resolve to current list by name/full_name
                r = repos[idx - 1]
                owner = r.get('owner', {}).get('login')
                name = r.get('name')
                full = r.get('full_name')

                if per_repo_required:
                    resp = input(f"Type '{name}' to confirm deletion of {full}, or press Enter to skip: ")
                    if resp.strip() != name:
                        print(f"Skipping {full}")
                        failures.append(full)
                        continue
                elif auto_confirm:
                    print(f"Auto-confirming {full}")

                print(f"Deleting {full}...")
                ok = delete_repo(session, owner, name)
                if ok:
                    print(f"Deleted {full}")
                    successes.append(full)
                    # remove from current repo list
                    repos = [x for x in repos if x.get('full_name') != full]
                else:
                    failures.append(full)

            # Ask whether to delete another one
            if repos:
                cont = input("Delete another repository? [y/N]: ")
                if cont.strip().lower() not in ("y", "yes"):
                    break

    print(f"\nSummary: {len(successes)} deleted, {len(failures)} failed")
    if successes:
        print("Deleted repositories:")
        for r in successes:
            print(f" - {r}")
    if failures:
        print("Failed to delete repositories:")
        for r in failures:
            print(f" - {r}")


if __name__ == "__main__":
    main()
