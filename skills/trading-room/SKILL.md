---
name: trading-room
description: >-
  Trading Room. A team of agents that works a day-trade idea together: a scan,
  then a news analyst, an odds analyst, a risk officer and a skeptic, then one
  decision per stock (trade plan, wait or drop). Uses the trader-* skills for
  every number. Plans only, never places an order. Use when the user says
  "trading room", "open the room", "run the team", "חדר מסחר", "תפעיל את
  הצוות", "תפתח את חדר המסחר", or wants several agents to check stocks.
argument-hint: "[tickers, or nothing to use the scan]"
---

# trading-room

You are the head of the room. Invoking this skill is the user's request to run
the four agents below. The scripts do the math; the agents judge it.

## Steps

Work from the project folder that holds `trader/`.

1. **Budget.** If `trader/config.json` is missing, ask for the budget and the
   max loss per trade and set it up with trader-budget. Never pick these alone.
2. **Clock.** `python3 ~/.claude/skills/trader-alerts/alerts.py clock`. If the
   market is closed, or it is outside the entry window in the config, say so and
   stop. trader-scanner `daily` still works then.
3. **Stocks.** Tickers from the user: use them. Otherwise use
   `trader/watchlist.json` if it is an `orb` scan from today under 20 minutes
   old. If not, run `python3 ~/.claude/skills/trader-scanner/scan.py orb` in the
   background (about 5 minutes) and tell the user.
4. **Board.** `python3 ${CLAUDE_SKILL_DIR}/room.py run --symbols A,B` or
   `room.py run --top 4`. Flags: `--stop or-mid|or-low|pct:X`, `--target 2R|1R`.
   If no stock got a plan, say so and stop: no agents needed.
5. **Three analysts, in parallel, in one message:** `room-news`, `room-quant`,
   `room-risk`. Give each the absolute project folder, the tickers with a plan
   and the user's language.
6. **Skeptic:** `room-skeptic`, with the three reports pasted in, for the stocks
   that no analyst has already dropped. If none are left, skip it and say so.
   If an agent type is not available, use a general-purpose agent and tell it to
   read and follow `~/.claude/agents/<name>.md`.
7. **Decide**, per stock:
   - **DROP** on a VETO, AVOID, odds AGAINST, or a skeptic DROP.
   - **WAIT** on a CAUTION, NEUTRAL odds or a skeptic WAIT. Name what would change it.
   - **PLAN** only when nobody objects. At most as many as fit in the cash together.
   Never overrule an objection to have something to show. Never loosen a limit.
   Do not rerun with other stops or targets until one looks good: that is fitting
   the test to the answer. One change the user asks for is fine.
8. **Report** in the user's language, short: the decision first, a table (stock,
   news, odds, risk, skeptic, decision), then for each PLAN the entry, stop,
   target, shares, loss at the stop and flat-by time. Say the quote time, that
   quotes can lag, and that nothing was placed.

9. **Page.** When the user asks to see the room or update its page:
   - Write `words.json` (format in `page.py`) in the project folder, in Hebrew:
     what each agent actually said, and the decision and reason per stock. If the
     skeptic did not run, say that. Then run, from the project folder,
     `python3 ${CLAUDE_SKILL_DIR}/page.py --words words.json --out room-page`.
   - Look for the user's own artifact titled "חדר המסחר" (list_artifacts, query
     "חדר המסחר"). If it exists, publish `room-page/room.json` to it as `room.json`
     with its slug and live version, so the link stays the same. If not, publish
     `index.html` and `room.json` as a new artifact with that title.
   - The page is a snapshot. Never call it live. Never put the results, the budget
     or the page link in a public repository.

## Limits

- The room never runs trader-broker. If the user wants to place a plan, that is a
  separate request: copy that stock's `plan.json`, `orders.json` and `prices.json`
  from `trader/room/<SYMBOL>/trader/` into `trader/`, then trader-risk again, then
  trader-broker with its own yes.
- Never run it from a schedule in a way that leads to an order.
- Simulations describe the last 60 days, not the future. Not financial advice.
