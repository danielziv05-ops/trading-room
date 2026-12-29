#!/usr/bin/env python3
"""Build the room page's data file from the last board and the room's words.

  page.py --words words.json --out room-page

words.json, written by the head of the room after the decision:
  {"headline": "...", "summary": "...",
   "says": {"head": "...", "news": "...", "quant": "...", "risk": "...", "skeptic": "..."},
   "status": {"head": "two or three words for the label above each agent", "news": "..."},
   "stocks": {"HUM": {"decision": "plan|wait|drop", "why": "..."}}}
Every number on the page comes from trader/room/board.json, never from words.json.
Writes room.json and a copy of page/index.html into the --out folder.
"""
import argparse, json, os, re, shutil, sys
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join("trader", "room", "board.json")
TEAM = [("head", "ראש החדר", "מחליט, אבל לא יכול לבטל התנגדות"),
        ("news", "אנליסט חדשות", "בודק מה מזיז את המניה"),
        ("quant", "אנליסט סיכויים", "קורא הדמיות והיסטוריה"),
        ("risk", "קצין סיכונים", "יכול לפסול, לא יכול להקל"),
        ("skeptic", "ספקן", "מחפש סיבות לא להיכנס")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(a.words, encoding="utf-8") as fh:
        words = json.load(fh)
    with open(BOARD, encoding="utf-8") as fh:
        board = json.load(fh)

    stocks = []
    for r in board["stocks"]:
        if not r.get("plan") or not r.get("sizing") or r["status"] == "no_simulation":
            continue
        sym, plan = r["symbol"], r["plan"]
        said = words["stocks"].get(sym)
        if not said or said.get("decision") not in ("plan", "wait", "drop"):
            sys.exit("page.py: words.json needs a decision (plan, wait or drop) for " + sym)
        if said["decision"] == "plan" and r["status"] != "within_limits":
            sys.exit("page.py: %s was blocked by the risk check, so it cannot be a plan" % sym)
        odds = {}
        for key, label in (("target_first", "target first"), ("stop_first", "stop first"), ("neither", "neither")):
            hit = re.search(label + r"\s+([\d.]+) %", r.get("replay") or "")
            if not hit:
                sys.exit("page.py: no simulation result for " + sym)
            odds[key] = float(hit.group(1))
        size = re.search(r"^Size: (\d+) shares.*= \$([\d.,]+?)\.?\s*$", r["sizing"], re.M)
        if not size:
            sys.exit("page.py: no size for " + sym)
        stocks.append(dict(odds, symbol=sym, price="%.2f" % r["price"], entry="%.2f" % plan["entry"],
                           stop="%.2f" % plan["stop"], target="%.2f" % plan["target"],
                           shares=int(size.group(1)), loss=size.group(2),
                           decision=said["decision"], why=said["why"]))

    ran = datetime.fromtimestamp(os.path.getmtime(BOARD), ZoneInfo("America/New_York"))
    data = {
        "headline": words["headline"], "summary": words["summary"],
        "when": "תמונת מצב מ-%s, %s שעון ניו יורק (%s בישראל). העמוד לא מתעדכן בזמן אמת. "
                "כדי לרענן אותו, מבקשים מ-Claude להפעיל את החדר ולעדכן את העמוד."
                % (ran.strftime("%d.%m.%Y"), ran.strftime("%H:%M"),
                   ran.astimezone(ZoneInfo("Asia/Jerusalem")).strftime("%H:%M")),
        "team": [{"id": i, "name": n, "job": j, "says": words["says"][i],
                  "status": words.get("status", {}).get(i, "")} for i, n, j in TEAM],
        "stocks": stocks}
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "room.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    shutil.copy(os.path.join(HERE, "page", "index.html"), os.path.join(a.out, "index.html"))
    print("Wrote %s with %d stocks." % (os.path.join(a.out, "room.json"), len(stocks)))


if __name__ == "__main__":
    main()
