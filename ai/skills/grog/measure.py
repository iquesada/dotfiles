#!/usr/bin/env python3
"""Measure grog runs from Claude Code transcripts, in any project on this machine.

  measure.py                      every run found, plus the baseline
  measure.py --since 2026-12-29   only runs started on or after that date
  measure.py --project NAME       only projects whose folder name contains NAME
  measure.py --json               machine-readable output

A run starts at each /grog command and ends at the first message the user sends after
the handoff file is written (or after the first MR opens, if there is no handoff).
Everything later in the same session is counted only in the "later" column. Dollars are API list prices, used as a common unit;
a subscription is not billed this way. Compare runs of similar size: divide the
cost by the changed lines (added + deleted, tests included) of the run's MRs.
Compare runs at the same effort too: the effort column shows the coordinator's,
then the agents' if it differs.

"to MR" is the minutes from /grog until the first MR is open, and "waiting" is how
many of those passed with nothing running until the user answered.
"""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

# USD per million tokens, checked 2026-12-28:
# input, 5m cache write, 1h cache write, cache read, output
PRICES = {"opus": (4, 5, 8, 0.20, 20), "sonnet": (2, 2.5, 4, 0.10, 10)}
AGENTS = ("carla", "elaine", "guybrush", "lechuck", "stan")
REBUILD_MIN = 15_000  # smaller cache misses are noise
COMMAND = "<command-name>/grog</command-name>"
LOADED = "/skills/grog"
CREATE = re.compile(r"\b(glab mr|gh pr) create\b")
HANDOFF = re.compile(r">\s*[\"']?[^\s\"'>]*/\.local/state/grog/[^\s/]+\.md")
MR_URL = re.compile(r"/(merge_requests|pull)/\d+")


def load(path):
    rows = []
    for line in path.open(errors="replace"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") in ("user", "assistant") and "timestamp" in row:
            row["t"] = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).timestamp()
            rows.append(row)
    return rows


def content(row):
    return row.get("message", {}).get("content")


def is_command(row):
    c = content(row)
    return row["type"] == "user" and isinstance(c, str) and COMMAND in c


def skill_args(rows, i):
    """The arguments if row i is Claude loading the skill itself, else None."""
    c = content(rows[i])
    if rows[i]["type"] != "assistant" or not isinstance(c, list):
        return None
    for b in c:
        if b.get("type") == "tool_use" and b.get("name") == "Skill" and b["input"].get("skill") == "grog":
            # A refused call never loads the skill's text.
            if any(LOADED in json.dumps(content(r)) for r in rows[i + 1:i + 6]):
                return b["input"].get("args") or ""
    return None


def is_tool_result(row):
    c = content(row)
    return isinstance(c, list) and any(b.get("type") == "tool_result" for b in c)


def is_user(row):
    """A message the user sent, not a tool result, notification or agent report."""
    return row["type"] == "user" and (row.get("origin") or {}).get("kind") == "human"


def efforts(rows):
    return {r["effort"] for r in rows if r["type"] == "assistant" and r.get("effort")}


def first_mr(logs):
    """When the first MR was opened: a create command that answered with its URL."""
    opened = []
    for rows in logs:
        creating = set()
        for r in rows:
            for b in content(r) if isinstance(content(r), list) else ():
                if b.get("type") == "tool_use":
                    command = str(b["input"].get("command", ""))
                    # A heredoc only writes the command into the ship file.
                    if CREATE.search(command) and "<<" not in command:
                        creating.add(b["id"])
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in creating:
                    if MR_URL.search(json.dumps(b.get("content"))):
                        opened.append(r["t"])
    return min(opened, default=None)


def finished(rows, opened):
    """When the user first wrote after the run was delivered; infinity if they have not."""
    delivered = opened
    for r in rows:
        for b in content(r) if r["type"] == "assistant" and isinstance(content(r), list) else ():
            if b.get("type") != "tool_use":
                continue
            path = b["input"].get("file_path", "") if b["name"] == "Write" else ""
            if "/.local/state/grog/" in path or HANDOFF.search(str(b["input"].get("command", ""))):
                delivered = max(r["t"], opened or 0)
                break
        else:
            continue
        break
    if delivered is None:
        return float("inf")
    return next((r["t"] for r in rows if is_user(r) and r["t"] > delivered), float("inf"))


def waiting(rows, logs, until):
    """Seconds with nothing running before each user message sent up to `until`."""
    times = sorted(r["t"] for log in [rows, *logs] for r in log)
    asked = [r["t"] for r in rows[1:] if is_user(r) and r["t"] <= until]
    return sum(t - max((x for x in times if x < t), default=t) for t in asked)


def measure(rows, unpriced):
    """Cost, cost of rebuilding expired caches, busy minutes and peak context."""
    calls = {}
    for r in rows:
        m = r["message"]
        if r["type"] == "assistant" and m.get("model") != "<synthetic>" and m.get("usage"):
            calls.setdefault(m["id"], {"model": m["model"]})["usage"] = m["usage"]
    cost = rebuild = peak = previous = 0
    for call in calls.values():
        u = call["usage"]
        price = next((p for name, p in PRICES.items() if name in call["model"]), None)
        if not price:
            unpriced.add(call["model"])
            price = (0,) * 5
        split = u.get("cache_creation") or {}
        w1 = split.get("ephemeral_1h_input_tokens", 0)
        w5 = u.get("cache_creation_input_tokens", 0) - w1
        read = u.get("cache_read_input_tokens", 0)
        fresh = u.get("input_tokens", 0)
        cost += fresh * price[0] + w5 * price[1] + w1 * price[2] + read * price[3]
        cost += u.get("output_tokens", 0) * price[4]
        lost = min(previous - read, w1 + w5)
        if lost > REBUILD_MIN:
            rebuild += lost * price[2 if w1 else 1]
        previous = fresh + w5 + w1 + read
        peak = max(peak, previous)
    # Time before a new message is waiting, not work.
    busy = sum(b["t"] - a["t"] for a, b in zip(rows, rows[1:])
               if b["type"] == "assistant" or is_tool_result(b))
    return {"cost": cost / 1e6, "rebuild": rebuild / 1e6, "minutes": busy / 60, "peak": peak}


def runs_in(session, unpriced):
    if LOADED not in session.read_text(errors="replace"):
        return
    rows = load(session)
    starts = {}
    for i, r in enumerate(rows):
        if is_command(r):
            text = content(r)
            starts[i] = text.split("<command-args>")[-1].split("</command-args>")[0] if "<command-args>" in text else ""
        elif (args := skill_args(rows, i)) is not None:
            starts[i] = args
    if not starts:
        return
    agents = []
    for meta in (session.with_suffix("") / "subagents").glob("*.meta.json"):
        log = meta.with_name(meta.name.replace(".meta.json", ".jsonl"))
        sub = load(log) if log.exists() else []
        # The first rows can carry the time of an earlier message, so go by the first reply.
        began = next((r["t"] for r in sub if r["type"] == "assistant"), None)
        if began:
            agents.append((json.loads(meta.read_text()).get("agentType"), began, sub))
    for i, end in zip(starts, [*starts][1:] + [len(rows)]):
        t0 = rows[i]["t"]
        t1 = rows[end]["t"] if end < len(rows) else float("inf")
        started_here = [a for a in agents if t0 <= a[1] < t1]
        opened = first_mr([rows[i:end], *(sub for _, _, sub in started_here)])
        stop = finished(rows[i:end], opened)
        run = [r for r in rows[i:end] if r["t"] < stop]
        main = measure(run, unpriced)
        everything = measure(rows[i:end], unpriced)["cost"]
        cost, minutes, started = Counter(), Counter(), Counter()
        rebuild = 0
        logs = []
        for name, began, sub in started_here:
            everything += measure(sub, unpriced)["cost"]
            if began < stop:
                sub = [r for r in sub if r["t"] < stop]
                name = name if name in AGENTS else "other"
                m = measure(sub, unpriced)
                cost[name] += m["cost"]
                minutes[name] += m["minutes"]
                started[name] += 1
                rebuild += m["rebuild"]
                logs.append(sub)
        effort = ["+".join(sorted(e)) for e in (efforts(run), set().union(*map(efforts, logs))) if e]
        yield {
            "run": f"{session.parent.name.split('-Projects-')[-1]} {starts[i]}".strip()[:40],
            "date": datetime.fromtimestamp(t0).strftime("%Y-%m-%d"),
            "total": round(main["cost"] + sum(cost.values()), 2),
            "later": round(everything - main["cost"] - sum(cost.values()), 2),
            "main": round(main["cost"], 2),
            "main_rebuild": round(main["rebuild"], 2),
            "main_peak_k": round(main["peak"] / 1e3),
            "agents": {k: round(v, 2) for k, v in sorted(cost.items())},
            "agent_rebuild": round(rebuild, 2),
            "agent_minutes": {k: round(v, 1) for k, v in sorted(minutes.items())},
            "agents_started": dict(sorted(started.items())),
            "effort": "/".join(dict.fromkeys(effort)),
            "to_mr_minutes": opened and round((opened - t0) / 60),
            "waiting_minutes": opened and round(waiting(run, logs, opened) / 60),
        }


def show(title, runs):
    print(f"\n{title}")
    if not runs:
        print("  no runs")
        return
    print(f"  {'run':34} {'date':10} {'effort':11} {'total':>6} {'later':>6} {'main':>5} {'agents':>6} {'rebuilt':>7} "
          f"{'agent min':>9} {'Stan':>4} {'to MR':>5} {'waiting':>7} {'lines':>5} {'$/100 lines':>11}")
    for r in runs:
        minutes = sum(r["agent_minutes"].values())
        stan = r["agent_minutes"].get("stan", 0) / minutes if minutes else 0
        lines = r.get("lines")
        per = f"{100 * r['total'] / lines:.2f}" if lines else "-"
        to_mr, waited = (("-" if r.get(k) is None else r[k]) for k in ("to_mr_minutes", "waiting_minutes"))
        print(f"  {r['run']:34} {r['date']:10} {r.get('effort') or '-':11} {r['total']:6.2f} {r['later']:6.2f} {r['main']:5.2f} "
              f"{sum(r['agents'].values()):6.2f} {r['agent_rebuild'] + r['main_rebuild']:7.2f} "
              f"{minutes:9.0f} {stan:4.0%} {to_mr:>5} {waited:>7} {lines or '-':>5} {per:>11}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--since", default="", metavar="YYYY-MM-DD")
    p.add_argument("--project", default="")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    unpriced = set()
    runs = [r for s in (Path.home() / ".claude/projects").glob("*/*.jsonl")
            if a.project in s.parent.name for r in runs_in(s, unpriced) if r["date"] >= a.since]
    runs.sort(key=lambda r: r["date"])
    if a.json:
        print(json.dumps(runs, indent=2))
    else:
        baseline = Path(__file__).resolve().with_name("baseline.json")
        if baseline.exists():
            show("Baseline (before the December 2026 rewrite)", json.loads(baseline.read_text())["runs"])
        show("Runs found", runs)
    if unpriced:
        print(f"No price for {', '.join(sorted(unpriced))}: counted as $0. Add it to PRICES.", file=sys.stderr)


if __name__ == "__main__":
    main()
