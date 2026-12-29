#!/usr/bin/env python3
"""Trading room pipeline: runs the trader-* tools for several stocks at once.

  room.py run --symbols KMI,GILD      the stocks you name
  room.py run --top 4                 newest scanner hits still above their level
  room.py wide --small                every breakout in the last scan plus small.txt,
                                      then the few whose odds do not lean to the stop
  room.py show                        the last board

Run it from the project folder (the one that holds trader/). Every stock gets its
own folder, trader/room/<SYMBOL>/trader/, so parallel runs never share files.
Reads and calculates only: it never runs trader-broker and never places an order.
"""
import argparse, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(HERE)
ROOM = os.path.join("trader", "room")
TICKER = re.compile(r"^[A-Z]{1,5}([.-][A-Z])?$")


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def tool(cwd, skill, script, *args):
    cmd = [sys.executable, os.path.join(SKILLS, skill, script)] + [str(a) for a in args]
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 124, "", "%s timed out" % script
    return r.returncode, r.stdout, r.stderr.strip()


def clock12(hhmm, add=5):
    h, m = map(int, hhmm.split(":"))
    t = h * 60 + m + add
    h, m = divmod(t, 60)
    return "%d:%02d %s" % ((h - 1) % 12 + 1, m, "PM" if h >= 12 else "AM")


def analyse(sym, stop, target):
    out = {"symbol": sym, "status": "error", "reason": ""}
    home = os.path.join(ROOM, sym)
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(os.path.join(home, "trader", "state"))
    # Same limits, same account, same record of today's trades as the main folder.
    for f in ("config.json", "portfolio.json", os.path.join("state", "broker.json")):
        if os.path.exists(os.path.join("trader", f)):
            shutil.copy(os.path.join("trader", f), os.path.join(home, "trader", f))

    code, txt, err = tool(home, "trader-entry", "entry.py", "check", sym, "--write", "--json")
    try:
        e = json.loads(txt)
    except ValueError:
        out["reason"] = err or txt.strip() or "no entry data"
        return out
    rng = e.get("opening_range") or {}
    trig, last = e.get("trigger") or {}, e.get("last") or {}
    out.update(level=e.get("level"), range_low=rng.get("low"), breakout=trig.get("time"),
               minutes_since=e.get("minutes_since"), prev_close=e.get("prev_close"))
    if e.get("status") != "triggered":
        out.update(status=e.get("status") or "no data", reason=e.get("reason") or "")
        return out

    code, txt, err = tool(home, "trader-alerts", "alerts.py", "quote", sym, "--write")
    prices = (load(os.path.join(home, "trader", "prices.json")) or {}).get("prices") or {}
    if not prices.get(sym):
        out["reason"] = err or "no fresh quote"
        return out
    price = round(float(prices[sym]), 2)
    out["price"] = price
    out["pct_over_level"] = round((price / e["level"] - 1) * 100, 2)
    if price <= e["level"]:
        out.update(status="fell_back", reason="the price is back at or under the breakout level")
        return out
    if e["now"][11:16] >= (e.get("no_entries_after") or "99:99"):
        out.update(status="expired", reason="past the last entry time")
        return out

    # Plan from the price now, not from the old breakout price.
    code, txt, err = tool(home, "trader-exit", "exit.py", "plan", "--entry", price, "--time",
                          clock12(last["bar_start"]), "--stop", stop, "--target", target, "--write")
    plan = load(os.path.join(home, "trader", "plan.json"))
    if code or not plan:
        out.update(status="refused", reason=err or txt.strip())
        return out
    out["plan"] = {k: plan.get(k) for k in ("entry", "entry_time", "stop", "stop_label", "target",
                                            "target_r", "risk_per_share", "flat_by")}

    code, txt, err = tool(home, "trader-timemachine", "timemachine.py", "run", "--until",
                          plan.get("flat_by") or "15:55", "--write")
    out["replay"] = txt.strip() if code == 0 else "FAILED: " + (err or txt.strip())

    code, txt, err = tool(home, "trader-budget", "size.py", "--write")
    orders = os.path.join(home, "trader", "orders.json")
    if code or not os.path.exists(orders):
        out.update(status="refused", reason=err or txt.strip())
        return out
    out["sizing"] = txt.strip()
    code, txt, err = tool(home, "trader-risk", "check.py")
    out["risk"] = (txt + "\n" + err).strip()
    out["status"] = "within_limits" if code == 0 else "blocked"
    if out["replay"].startswith("FAILED") and code == 0:
        out.update(status="no_simulation", reason="the odds could not be checked, so it cannot be a plan")
    return out


def affordable():
    """The last scan and its hits that cost less than one position."""
    w = load(os.path.join("trader", "watchlist.json")) or {}
    if w.get("mode") != "orb" or not w.get("hits"):
        sys.exit("room.py: no opening-range scan in trader/watchlist.json. Run trader-scanner orb first.")
    c = load(os.path.join("trader", "config.json")) or {}
    cap = min(c.get("max_order_usd") or 1e9,
              (c.get("budget") or 1e9) * (c.get("max_position_pct") or 100) / 100)
    return w, [h for h in w["hits"] if h["price"] <= cap and TICKER.match(h["symbol"])], cap


def wide(small, stop, target):
    """Plan and simulate every affordable breakout; print the few worth the agents' time."""
    w, hits, cap = affordable()
    syms = [h["symbol"] for h in hits]
    if small:
        with open(os.path.join(HERE, "small.txt"), encoding="utf-8") as fh:
            syms += fh.read().split()
    syms = list(dict.fromkeys(syms))
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(lambda s: analyse(s, stop, target), syms))
    rows = [r for r in rows if r.get("price", 0) <= cap]
    os.makedirs(ROOM, exist_ok=True)
    with open(os.path.join(ROOM, "wide.json"), "w", encoding="utf-8") as fh:
        json.dump({"as_of": w.get("as_of"), "stocks": rows}, fh)
    count, keep = {}, []
    for r in rows:
        count[r["status"]] = count.get(r["status"], 0) + 1
        if r["status"] != "within_limits":
            continue
        toward = re.search(r"^(Leans|Strongly) toward the stop", r["replay"], re.M)
        avg = re.search(r"Average R: ([+-][\d.]+)", r["replay"])
        if toward or not avg:
            count["odds toward the stop"] = count.get("odds toward the stop", 0) + 1
        else:
            keep.append((float(avg.group(1)), r))
    keep.sort(key=lambda x: -x[0])
    print("Scan of %s: %d hits, %d affordable (up to $%.0f a share), %d stocks analysed with the extras."
          % (w.get("as_of"), len(w["hits"]), len(hits), cap, len(syms)))
    print("Results: " + ", ".join("%s %d" % kv for kv in sorted(count.items())))
    for avg, r in keep:
        p = r["plan"]
        print("%-5s price %.2f  breakout %s  average R %+.3f  stop %.2f%% away" % (
            r["symbol"], r["price"], r["breakout"], avg, p["risk_per_share"] / p["entry"] * 100))
    if keep:
        print("Next: room.py run --symbols " + ",".join(r["symbol"] for _, r in keep[:8]))
        print("These are the best of many, so some look good by luck alone. Tell the odds analyst and the skeptic.")
    else:
        print("No stock whose odds do not lean to the stop. That is a normal answer.")


def newest_hits(top):
    """Newest breakouts first, still above their level."""
    w, hits, _ = affordable()
    hits = hits[-20:][::-1]
    os.makedirs(ROOM, exist_ok=True)
    tmp = os.path.join("room", "quotes.json")
    path = os.path.join("trader", tmp)
    if os.path.exists(path):
        os.remove(path)
    tool(".", "trader-alerts", "alerts.py", "quote", *[h["symbol"] for h in hits], "--write", path)
    now = (load(path) or {}).get("prices") or {}
    keep = [h["symbol"] for h in hits if now.get(h["symbol"], 0) > h["or_high"]]
    print("Scan of %s: %d newest affordable hits checked, %d still above their level."
          % (w.get("as_of"), len(hits), len(keep)))
    return keep[:top]


def show(board):
    for r in board["stocks"]:
        print("\n=== %s: %s %s" % (r["symbol"], r["status"].upper(), r["reason"]))
        if r.get("breakout"):
            print("breakout %s (%s min ago) over %s; price %s (%s%% over)" % (
                r["breakout"], r.get("minutes_since"), r.get("level"), r.get("price"), r.get("pct_over_level")))
        if r.get("plan"):
            p = r["plan"]
            print("plan: entry %(entry)s  stop %(stop)s  target %(target)s (%(target_r)sR)  risk %(risk_per_share)s a share" % p)
        for k in ("replay", "sizing", "risk"):
            if r.get(k):
                print("--- %s\n%s" % (k, r[k]))
    print("\nNothing was placed. Free quotes can lag. Not financial advice.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--symbols")
    r.add_argument("--top", type=int, default=4)
    r.add_argument("--stop", default="or-mid")
    r.add_argument("--target", default="2R")
    d = sub.add_parser("wide")
    d.add_argument("--small", action="store_true", help="also check the tickers in small.txt")
    d.add_argument("--stop", default="or-mid")
    d.add_argument("--target", default="2R")
    sub.add_parser("show")
    a = ap.parse_args()
    path = os.path.join(ROOM, "board.json")
    if a.cmd == "show":
        b = load(path)
        if not b:
            sys.exit("room.py: no board yet")
        return show(b)
    if not os.path.exists(os.path.join("trader", "config.json")):
        sys.exit("room.py: no trader/config.json. Set the budget first with trader-budget.")
    if a.cmd == "wide":
        return wide(a.small, a.stop, a.target)
    syms = [s.strip().upper() for s in a.symbols.split(",") if s.strip()] if a.symbols else newest_hits(a.top)
    bad = [s for s in syms if not TICKER.match(s)]
    if bad:
        sys.exit("room.py: not a ticker: " + ", ".join(bad))
    if not syms:
        sys.exit("room.py: no stock qualifies right now. That is a normal answer.")
    syms = list(dict.fromkeys(syms))[:8]
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda s: analyse(s, a.stop, a.target), syms))
    board = {"stop": a.stop, "target": a.target, "stocks": rows}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(board, fh, indent=2)
    show(board)


if __name__ == "__main__":
    main()
