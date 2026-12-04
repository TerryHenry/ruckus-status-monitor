#!/usr/bin/env python3
"""Watch https://status.ruckus.cloud and email alerts through GitHub issues.

Runs from the scheduled GitHub Actions workflow. Each run reads the page's own
JSON feed, compares every product / component / region with state.json, and:

  * something leaves Operational -> opens an issue (or comments on the open one)
  * everything back to Operational -> comments "recovered" and closes the issue
  * the page cannot be read for FAIL_ISSUE_AFTER runs in a row -> issue as well

GitHub emails the repo owner for each new issue and comment. The issue
commands use the gh CLI that GitHub's runners already have.
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://status.ruckus.cloud/api/v1/public/status"
PAGE = "https://status.ruckus.cloud/"
STATE = Path(__file__).resolve().parent / "state.json"
FAIL_ISSUE_AFTER = 6  # about 30 minutes at a 5-minute schedule
OWNER = os.environ.get("OWNER", "")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def gh(*args):
    out = subprocess.run(["gh", *args], capture_output=True, text=True, check=True)
    return out.stdout.strip()


def open_issue(title, body):
    url = gh("issue", "create", "--title", title, "--body", body)
    print("opened", url)
    return int(url.rstrip("/").rsplit("/", 1)[1])


def comment(num, body):
    gh("issue", "comment", str(num), "--body", body)
    print("commented on", num)


def close(num, body):
    comment(num, body)
    gh("issue", "close", str(num))
    print("closed", num)


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "ruckus-status-monitor"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    states = {}
    for p in data["products"]:
        for c in p["components"]:
            for reg in c["regions"]:
                key = f'{p["product_name"]} / {c["component_name"]} / {reg["region_name"]}'
                states[key] = {"state": reg.get("state", "?"),
                               "summary": reg.get("summary") or ""}
    return states


def line(key, s):
    extra = f" ({s['summary']})" if s.get("summary") else ""
    return f"- **{key}**: {s['state'].capitalize()}{extra}"


def footer():
    cc = f"\n\ncc @{OWNER}" if OWNER else ""
    return f"\n\nChecked {now()} - {PAGE}{cc}"


def main():
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    prev = st.get("states")
    issue = st.get("issue")
    fails = st.get("fails", 0)

    if "--test" in sys.argv:
        n = open_issue("TEST: RUCKUS status monitor email check",
                       "This is a test alert from the monitor. If you got this "
                       "by email, alerts work. It closes itself." + footer())
        close(n, "Test finished.")
        return

    try:
        cur = fetch()
    except Exception as e:
        fails += 1
        print(f"fetch failed ({fails}): {e}")
        if fails == FAIL_ISSUE_AFTER:
            msg = (f"The status page could not be read for {fails} checks in a row.\n\n"
                   f"Last error: `{e}`")
            if issue:
                comment(issue, msg + footer())
            else:
                issue = open_issue("RUCKUS status page unreachable", msg + footer())
        st["fails"] = fails
        st["issue"] = issue
        STATE.write_text(json.dumps(st, indent=1, sort_keys=True) + "\n")
        return

    if fails >= FAIL_ISSUE_AFTER and issue:
        comment(issue, "The status page is reachable again." + footer())
    fails = 0

    if prev is None:
        prev = {k: {"state": "operational"} for k in cur}
        print(f"baseline: {len(cur)} entries")

    changed = [k for k in cur if prev.get(k, {}).get("state", "operational") != cur[k]["state"]]
    bad_now = {k: v for k, v in cur.items() if v["state"] != "operational"}
    went_bad = [k for k in changed if cur[k]["state"] != "operational"]
    recovered = [k for k in changed if cur[k]["state"] == "operational"]
    for k in changed:
        print(f"CHANGE {k}: {prev.get(k, {}).get('state')} -> {cur[k]['state']}")

    if changed:
        parts = []
        if went_bad:
            parts.append("**Not Operational:**\n" + "\n".join(line(k, cur[k]) for k in went_bad))
        if recovered:
            parts.append("**Back to Operational:**\n" + "\n".join(f"- {k}" for k in recovered))
        body = "\n\n".join(parts)
        if bad_now:
            still = [k for k in bad_now if k not in went_bad]
            if still:
                body += "\n\n**Still not Operational:**\n" + "\n".join(line(k, cur[k]) for k in still)
            if issue:
                comment(issue, body + footer())
            else:
                first = went_bad[0] if went_bad else next(iter(bad_now))
                more = f" (+{len(bad_now) - 1} more)" if len(bad_now) > 1 else ""
                title = f"RUCKUS {first}: {cur[first]['state'].capitalize()}{more}"
                issue = open_issue(title, body + footer())
        elif issue:
            close(issue, body + "\n\nAll components are Operational again." + footer())
            issue = None
    elif issue and not bad_now and st.get("fails", 0) >= FAIL_ISSUE_AFTER:
        # The issue was only about the page being unreachable.
        close(issue, "All components are Operational." + footer())
        issue = None

    STATE.write_text(json.dumps({"states": cur, "issue": issue, "fails": fails},
                                indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
