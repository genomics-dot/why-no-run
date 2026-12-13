#!/usr/bin/env python3
"""Explain the pull_request trigger of a named GitHub Actions workflow."""
import argparse
import base64
import json
import re
import subprocess
import sys
from urllib.parse import quote

import yaml


class Inconclusive(Exception):
    pass


def api(path):
    result = subprocess.run(
        ["gh", "api", "--hostname", "github.com", path],
        capture_output=True, text=True, timeout=35,
    )
    if result.returncode:
        raise Inconclusive(result.stderr.strip() or "GitHub request failed.")
    return json.loads(result.stdout)


def match(pattern, value):
    # Only syntax whose GitHub behavior is unambiguous here is supported.
    if not isinstance(pattern, str) or not re.fullmatch(r"[\w./ *-]+", pattern):
        raise Inconclusive(f"Unsupported glob {pattern!r}")
    if pattern == "**":
        return True
    if pattern.endswith("/**") and "**" not in pattern[:-3]:
        prefix = re.escape(pattern[:-3]).replace(r"\*", "[^/]*")
        return bool(re.fullmatch(prefix + "/.*", value))
    if "**" in pattern:
        raise Inconclusive(f"Unsupported recursive glob {pattern!r}")
    return bool(re.fullmatch(re.escape(pattern).replace(r"\*", "[^/]*"), value))


def selected(value, patterns, ignore):
    if not isinstance(patterns, list) or not patterns:
        raise Inconclusive("Expected a nonempty list of glob patterns.")
    included = False
    for p in patterns:
        if not isinstance(p, str) or (ignore and p.startswith("!")):
            raise Inconclusive(f"Unsupported filter {p!r}")
        negative = p.startswith("!")
        if match(p[1:] if negative else p, value):
            included = not negative
    return not included if ignore else included


def filter_values(trigger, key, values):
    ignore = key + "-ignore"
    if key in trigger and ignore in trigger:
        raise Inconclusive(f"Workflow contains both {key} and {ignore}.")
    name = key if key in trigger else ignore if ignore in trigger else None
    if name is None:
        return None
    accepted = [value for value in values if selected(value, trigger[name], name == ignore)]
    return name, trigger[name], accepted


def diagnose(pr_url, filename):
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9]\d*)/?", pr_url)
    if not m or (filename and not re.fullmatch(r"[A-Za-z0-9_ .-]+\.ya?ml", filename)):
        raise Inconclusive("Supply a github.com pull request URL and workflow filename.")
    repo, number = m.groups()
    root = f"repos/{repo}"
    pr = api(f"{root}/pulls/{number}")
    head = pr["head"]["sha"]
    base = pr["base"]["sha"]
    if filename is None:
        entries = api(f"{root}/contents/.github/workflows?ref={head}")
        if not isinstance(entries, list):
            raise Inconclusive("No workflow directory at the PR head.")
        print(f"Workflows at {repo} #{number}, revision {head[:10]}:")
        for entry in entries:
            if entry["type"] == "file" and entry["name"].endswith((".yml", ".yaml")):
                print("  " + entry["name"])
        print("Run again with the filename to explain its trigger.")
        return
    loc = ".github/workflows/" + quote(filename, safe="")
    # Refuse to guess which version GitHub evaluated if the two snapshots differ.
    doc = api(f"{root}/contents/{loc}?ref={head}")
    base_doc = api(f"{root}/contents/{loc}?ref={base}")
    if doc["sha"] != base_doc["sha"]:
        raise Inconclusive("Base and head workflow files differ. Inspect the workflow used for this event.")
    raw = base64.b64decode(doc["content"], validate=False).decode()
    if len(raw) > 500_000:
        raise Inconclusive("Workflow is too large to inspect.")
    workflow = yaml.load(raw, Loader=yaml.BaseLoader)
    if not isinstance(workflow, dict) or "on" not in workflow:
        raise Inconclusive("Missing or unsupported workflow trigger.")
    triggers = workflow["on"]
    if isinstance(triggers, str):
        triggers = {triggers: {}}
    elif isinstance(triggers, list):
        triggers = {event: {} for event in triggers}
    if not isinstance(triggers, dict) or not all(isinstance(key, str) for key in triggers):
        raise Inconclusive("Unsupported trigger structure.")
    print(f"{repo} #{number} · {filename} · {head[:10]}")
    print(f"Source: https://github.com/{repo}/blob/{head}/{loc}")
    if "pull_request" not in triggers:
        print("No pull_request trigger. Declared events: " + ", ".join(triggers) + ".")
        if "push" in triggers and pr["head"].get("repo") and pr["head"]["repo"]["full_name"].lower() != repo.lower():
            print("The contributor pushed to a fork. That push does not trigger the upstream push workflow.")
        return
    trigger = triggers["pull_request"] or {}
    if not isinstance(trigger, dict):
        raise Inconclusive("Unsupported pull_request configuration.")
    branch = pr["base"]["ref"]
    branch_filter = filter_values(trigger, "branches", [branch])
    if branch_filter and not branch_filter[2]:
        print(f"Base branch {branch!r} is excluded by {branch_filter[0]} = {branch_filter[1]!r}.")
        return
    if "paths" in trigger or "paths-ignore" in trigger:
        total = pr["changed_files"]
        if not 0 < total <= 300 or pr["commits"] > 1000:
            raise Inconclusive("This diff exceeds the supported file/commit window or is empty.")
        files = []
        for page in range(1, (total + 99) // 100 + 1):
            files.extend(api(f"{root}/pulls/{number}/files?per_page=100&page={page}"))
        if len(files) != total or any(f["status"] == "renamed" for f in files):
            raise Inconclusive("Incomplete or renamed-file diff. Inspect the event manually.")
        current = api(f"{root}/pulls/{number}")
        if (current["head"]["sha"], current["base"]["sha"]) != (head, base):
            raise Inconclusive("The PR changed during inspection. Run again.")
        paths = [f["filename"] for f in files]
        name, rules, accepted = filter_values(trigger, "paths", paths)
        if not accepted:
            print(f"Files excluded: {total} of {total} by {name} = {rules!r}.")
            for path in paths[:6]:
                print(f"  {path}")
            print("This pull_request path filter predicts no run for this diff.")
            return
    print("No exclusion found in the supported event, base-branch, and path checks.")
    print("Actual run history, required checks, event subtypes, and job conditions are outside this test.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pull_request")
    parser.add_argument("workflow", nargs="?", help="Workflow filename, for example deployment.yml")
    args = parser.parse_args()
    try:
        diagnose(args.pull_request, args.workflow)
    except (Inconclusive, OSError, subprocess.TimeoutExpired, yaml.YAMLError, ValueError) as exc:
        sys.exit(f"Inconclusive: {exc}")
