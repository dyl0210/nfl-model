"""Tonight's NHL games: model goal distributions vs Kalshi open totals (KXNHLTOTAL). PAPER leans only.
Probable goalie = the team's most frequent starter over its last 5 games (confirm before betting)."""
import json, sys, urllib.request
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(ROOT.parent / "src"))
import model as M, probs
from totals_test import p_total_over, FIX
UA = {"User-Agent": "Mozilla/5.0"}
API = "https://api.elections.kalshi.com/trade-api/v2"

def main():
    today = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
    sch = json.load(urllib.request.urlopen(urllib.request.Request(f"https://api-web.nhle.com/v1/schedule/{today}", headers=UA), timeout=30))
    gm = [g for d in sch.get("gameWeek", []) if d["date"] == today for g in d["games"] if g.get("gameState") in ("FUT", "PRE")]
    games = pd.read_parquet(ROOT / "data/games.parquet")
    starters = {}
    for team in set(games.home) | set(games.away):
        z = games[(games.home == team) | (games.away == team)].sort_values("date").tail(5)
        gk = [r.home_goalie if r.home == team else r.away_goalie for r in z.itertuples()]
        starters[team] = pd.Series(gk).mode().iloc[0] if gk else None
    # confirmed-goalie overrides: python3 nhl/src/tonight.py CGY=Cooley DET=Tarasov
    pg = pd.read_parquet(ROOT / "data/player_games.parquet")
    gks = pg[pg.pos == "goalies"].drop_duplicates("player", keep="last")
    for arg in sys.argv[1:]:
        team, nm = arg.split("=")
        hit = gks[gks.name.str.contains(nm, case=False)]
        if len(hit):
            starters[team] = hit.player.iloc[0]; print("override", team, "->", hit.name.iloc[0])
    new = pd.DataFrame([dict(game=g["id"], season=g["season"], date=today, start=g["startTimeUTC"], home=g["homeTeam"]["abbrev"],
                             away=g["awayTeam"]["abbrev"], home_goals=np.nan, away_goals=np.nan, reg_home=0, reg_away=0,
                             last_period="REG", home_goalie=starters.get(g["homeTeam"]["abbrev"]),
                             away_goalie=starters.get(g["awayTeam"]["abbrev"]), home_pp=0, away_pp=0) for g in gm])
    orig = games.copy()
    pd.concat([games, new]).to_parquet(ROOT / "data/games.parquet")
    try:
        pr = json.load(open(ROOT / "data/model_params.json"))
        g, s = M.build(pr["params"])
    finally:
        orig.to_parquet(ROOT / "data/games.parquet")
    g = g[g.game.isin(new.game)].reset_index(drop=True)
    # goalie ratings for UNPLAYED games: each goalie's full-history GSAx per unblocked shot (shrunk, as in the model)
    rate = M.goalie_now(s, pr["params"]["gk"], pr["params"].get("gk_hl"))     # career + current form (tuned half-life)
    g["h_gk"] = g.home_goalie.map(rate).fillna(0.0); g["a_gk"] = g.away_goalie.map(rate).fillna(0.0)
    th = np.array(pr.get("theta_full", pr["theta"])); act = pr.get("active", [])
    lh, la = M.lambdas(g, th[:5], list(zip(act, th[7:])))
    _, _, joint = M.outcome_probs(lh, la, th[5] * (g.roll_tie.values / 0.21), th[6])
    ms = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker=KXNHLTOTAL&status=open&limit=1000", timeout=30))["markets"]
    rows = []
    for i, r in g.iterrows():
        inv = {v: k for k, v in FIX.items()}
        code = today[2:4] + pd.Timestamp(today).strftime("%b").upper() + today[8:10] + inv.get(r.away, r.away) + inv.get(r.home, r.home)
        for m in ms:
            if m["event_ticker"].split("-")[1] != code:
                continue
            line = float(m.get("floor_strike") or int(m["ticker"].split("-")[-1]) - 0.5)
            p = p_total_over(joint, i, line, th[6])
            b, a = float(m["yes_bid_dollars"]), float(m["yes_ask_dollars"])
            if not (0 < b < a < 1):
                continue
            ey = p - a - float(probs.kalshi_fee(a)); en = (1 - p) - (1 - b) - float(probs.kalshi_fee(1 - b))
            rows.append(dict(game=f"{r.away}@{r.home}", start_et=pd.Timestamp(r.start).tz_convert("America/New_York").strftime("%I:%M %p"),
                             exp_goals=round(lh[i] + la[i] + 0.22, 2), line=f"over {line}", model=round(p, 3), bid=b, ask=a,
                             spread=round(a - b, 2), edge_over=round(ey, 3), edge_under=round(en, 3),
                             gk_rating=f"{r.a_gk:+.4f} / {r.h_gk:+.4f}"))
    d = pd.DataFrame(rows)
    d["best"] = d[["edge_over", "edge_under"]].max(axis=1)
    pd.set_option("display.width", 220)
    print(d.sort_values("best", ascending=False).drop(columns=["gk_rating"]).head(15).to_string(index=False))
    d.to_csv(ROOT / f"paper/nhl_totals_{today}.csv", index=False)

if __name__ == "__main__":
    (ROOT / "paper").mkdir(exist_ok=True); main()
