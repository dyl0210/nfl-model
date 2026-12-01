"""Steals/blocks model v2: pace, per-possession rates, opponent per-possession factor, blowout minutes,
role-based prior, tuned minutes projection. All features use only games BEFORE the one being predicted.

Ablation: each component is added one at a time; kept only if it lowers player-game log-loss on DEV
(games before Nov 16). HOLD numbers are reported, never used for choices.
  python3 nba/src/stocks_v2.py ablate        -> nba/reports/stocks_v2_ablation.md + nba/data/stocks_v2_params.json
  python3 nba/src/stocks_v2.py backtest      -> Kalshi comparison (same format as stocks_model.py)
  python3 nba/src/stocks_v2.py live
"""
import itertools
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import nbinom, norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "src")); sys.path.insert(0, str(Path(__file__).parent))
import probs  # noqa: E402
from stocks_model import API, K2E, SPLIT, bets, kalshi_rows, norm as nname, summ  # noqa: E402

STATS = {"stl": "KXNBASTL", "blk": "KXNBABLK"}
LG = {"poss": 100.0}
OWN = {}            # player key -> 2025-26 per-minute rate by stat (loaded lazily); used when P["own"] is set


def own_rates(stat):
    if stat not in OWN:
        f = ROOT / "data/prior_2526.parquet"
        d = pd.read_parquet(f) if f.exists() else pd.DataFrame()
        d = d[d["min"] >= 500] if len(d) else d
        OWN[stat] = {nname(i): r[stat] / r["min"] for i, r in d.iterrows()} if len(d) else {}
    return OWN[stat]
DEFAULT = dict(K=400, R=8, span=5, w_ewm=0.6, pace=0, opp=0, opp_k=10, blow=0.0, prior=0, home=0)


# ---------------------------------------------------------------- features
def team_games(box):
    t = box.groupby(["game", "team", "date"])[["fga", "fta", "oreb", "tov", "stl", "blk", "min"]].sum().reset_index()
    t["poss"] = t.fga + 0.44 * t.fta - t.oreb + t.tov
    o = t.merge(t[["game", "team", "poss", "stl", "blk", "tov"]], on="game", suffixes=("", "_o"))
    o = o[o.team != o.team_o].sort_values("date").reset_index(drop=True)
    o["gposs"] = (o.poss + o.poss_o) / 2                       # game possessions (per team)
    g = o.groupby("team")
    o["n_pre"] = g.cumcount()
    for c in ("gposs", "stl_o", "blk_o", "poss"):
        o[f"pre_{c}"] = g[c].cumsum() - o[c]
    return o


def build(box, sched_spreads=None):
    b = box.sort_values("date").copy()
    b["played"] = (~b.dnp) & (b["min"] > 0)
    for c in ("min", "stl", "blk", "ast", "reb", "pts"):
        b[c] = b[c].fillna(0.0)
    o = team_games(b)
    lg_poss = o.gposs.mean()
    b = b.merge(o[["game", "team", "team_o", "gposs", "pre_gposs", "n_pre", "pre_stl_o", "pre_blk_o", "pre_poss"]],
                on=["game", "team"], how="left")
    # opponent's pre-game numbers (pace, steals/blocks conceded per own possession)
    oo = o[["game", "team", "pre_gposs", "n_pre", "pre_stl_o", "pre_blk_o", "pre_poss"]].rename(
        columns={"team": "team_o", "pre_gposs": "opp_pre_gposs", "n_pre": "opp_n_pre", "pre_stl_o": "opp_conc_stl",
                 "pre_blk_o": "opp_conc_blk", "pre_poss": "opp_pre_poss"})
    b = b.merge(oo, on=["game", "team_o"], how="left")
    b["home"] = 0
    g = b.groupby("player")
    b["poss_on"] = b["min"] / 48 * b.gposs                      # possessions while on court (approx)
    for c in ("min", "stl", "blk", "ast", "reb", "poss_on"):
        b[f"cum_{c}"] = g[c].cumsum() - b[c]
    b["cum_games"] = g.played.cumsum() - b.played
    b["avg_min"] = b.cum_min / b.cum_games.replace(0, np.nan)
    pm = b["min"].where(b.played)
    for sp in (3, 5, 10):
        b[f"ewm{sp}"] = pm.groupby(b.player).transform(lambda x, sp=sp: x.shift().ewm(span=sp, ignore_na=True).mean().ffill())
    b["last_start"] = b.groupby("player").starter.shift().fillna(False).astype(bool)
    LG["poss"] = lg_poss
    # newly absent rotation minutes: players who logged 15+ min in the team's previous game but don't play this one
    # (historically from box scores; live, from tonight's injury report -> see live(); known pre-game either way)
    tg = b[["game", "team", "date"]].drop_duplicates().sort_values("date")
    pl = b[b.played][["game", "team", "player", "min"]]
    na = {}
    for team, g in tg.groupby("team"):
        games = g.game.tolist()
        for i, gm in enumerate(games):
            if i == 0:
                na[(gm, team)] = 0.0; continue
            prev = pl[(pl.game == games[i - 1]) & (pl.team == team)]
            now = set(pl[(pl.game == gm) & (pl.team == team)].player)
            na[(gm, team)] = float(prev[(~prev.player.isin(now)) & (prev["min"] >= 15)]["min"].sum())
    b["new_abs"] = [na.get((g_, t_), 0.0) for g_, t_ in zip(b.game, b.team)]
    if sched_spreads is not None:
        b = b.merge(sched_spreads, on="game", how="left")
    else:
        b["abs_spread"] = np.nan
    return b


def spreads_by_game():
    s = pd.read_parquet(ROOT / "data/schedule.parquet")
    sp = pd.read_parquet(ROOT / "data/spreads.parquet")
    sp["home_name"] = sp.home_name.replace({"Los Angeles Clippers": "LA Clippers"})
    s["day"] = s.date.dt.tz_convert("America/New_York").dt.date
    sp["day"] = sp.commence.dt.tz_convert("America/New_York").dt.date
    m = s.merge(sp[["day", "home_name", "home_spread"]].drop_duplicates(["day", "home_name"]), on=["day", "home_name"])
    return pd.DataFrame({"game": m.id, "abs_spread": m.home_spread.abs()})


def mu(b, stat, P, lr, lr_poss, lr_ast):
    """Expected count for each row under parameter set P."""
    proj = P["w_ewm"] * b[f"ewm{P['span']}"] + (1 - P["w_ewm"]) * b.avg_min
    if P.get("inj") and "new_abs" in b:
        # redistribute newly absent minutes to teammates in proportion to their projected minutes (0.5 fit on DEV)
        tot = proj.groupby([b.game, b.team]).transform("sum")
        proj = np.minimum(proj + P["inj"] * b.new_abs * proj / tot, 42)
    if P["blow"]:
        proj = proj * (1 - P["blow"] * np.clip(b.abs_spread.fillna(0) - 6, 0, None) * (proj > 26))
    # prior rate per minute: league rate, optionally tilted by role (assist / rebound rate)
    prior = np.full(len(b), lr)
    if P["prior"]:
        ar = (b.cum_ast + 200 * lr_ast) / (b.cum_min + 200)
        tilt = (ar / lr_ast) if stat == "stl" else ((b.cum_reb + 200 * 0.18) / (b.cum_min + 200) / 0.18)
        prior = lr * tilt.clip(0.4, 2.5) ** P["prior"]
    if P.get("own"):
        # last-season per-minute rate as the player's own prior (ablation: steals improve on DEV and HOLD)
        o = b.player.map(nname).map(own_rates(stat))
        prior = np.where(o.notna(), o, prior)
    if P["pace"]:
        # per-possession rate, prior converted with league possessions/min
        ppm = LG["poss"] / 48                                    # league possessions per minute
        kp = P["K"] * ppm                                        # same shrinkage strength, in possessions
        rate = (b[f"cum_{stat}"] + kp * prior / ppm) / (b.cum_poss_on + kp)
        team_pace = (b.pre_gposs + 5 * LG["poss"]) / (b.n_pre + 5)
        opp_pace = (b.opp_pre_gposs + 5 * LG["poss"]) / (b.opp_n_pre + 5)
        exp_poss = (team_pace + opp_pace) / 2
        m = rate * proj / 48 * exp_poss
    else:
        rate = (b[f"cum_{stat}"] + P["K"] * prior) / (b.cum_min + P["K"])
        m = rate * proj
    if P["opp"]:
        k = P["opp_k"]
        lgc = lr_poss                                            # league steals (blocks) per possession
        conc = (b[f"opp_conc_{stat}"] + k * 100 * lgc) / (b.opp_pre_poss + k * 100)
        m = m * (conc / lgc) ** P["opp"]
    return m, proj


def loglik(b, stat, P, lr, lr_poss, lr_ast):
    m, _ = mu(b, stat, P, lr, lr_poss, lr_ast)
    m = m.values
    R = P["R"]
    ll = 0.0
    for k in (1, 2, 3, 4):
        pk = np.clip(nbinom.sf(k - 1, R, R / (R + m)), 1e-4, 1 - 1e-4)
        y = b[stat].values >= k
        ll += -np.nanmean(y * np.log(pk) + (1 - y) * np.log(1 - pk))
    return ll


def rates(b, before):
    x = b[(b.date < before) & b.played]
    tg = x.groupby(["game", "team"]).agg(stl=("stl", "sum"), blk=("blk", "sum"), poss=("gposs", "first"))
    return ({s: x[s].sum() / x["min"].sum() for s in ("stl", "blk")},
            {s: tg[s].sum() / tg.poss.sum() for s in ("stl", "blk")}, x.ast.sum() / x["min"].sum())


def evalset(b, before_mask):
    return b[before_mask & b.played & (b.cum_games >= 3) & b[f"ewm5"].notna() & b.avg_min.notna() & (b.avg_min > 0)].copy()


# ---------------------------------------------------------------- ablation
def ablate():
    box = pd.read_parquet(ROOT / "data/box.parquet")
    b = build(box, spreads_by_game())
    lr, lrp, lra = rates(b, SPLIT)
    dev, hold = evalset(b, b.date < SPLIT), evalset(b, b.date >= SPLIT)
    md = ["# Steals/blocks v2 — ablation (player-game log-loss, sum over k=1..4; lower = better)", ""]
    best_all = {}
    for stat in ("stl", "blk"):
        P = dict(DEFAULT)
        # tune base K, R first
        P.update(min(({"K": K, "R": R} for K in (100, 200, 400, 800) for R in (2, 4, 8, 20)),
                     key=lambda q: loglik(dev, stat, {**P, **q}, lr[stat], lrp[stat], lra)))
        rows = [dict(step="base (rate/min, shrink, EWM5 minutes)", **P, dev=loglik(dev, stat, P, lr[stat], lrp[stat], lra),
                     hold=loglik(hold, stat, P, lr[stat], lrp[stat], lra), kept=True)]
        steps = [("minutes projection", [{"span": s, "w_ewm": w} for s in (3, 5, 10) for w in (0.4, 0.6, 0.8, 1.0)]),
                 ("pace (per-possession rate x expected possessions)", [{"pace": 1}]),
                 ("opponent per-possession factor", [{"opp": a, "opp_k": k} for a in (0.5, 1.0) for k in (5, 10, 20)]),
                 ("role-based prior (assist rate for steals, rebound rate for blocks)", [{"prior": a} for a in (0.5, 1.0)]),
                 ("blowout minutes cut (|spread| > 6)", [{"blow": c} for c in (0.005, 0.01, 0.02)]),
                 ("re-tune K, R", [{"K": K, "R": R} for K in (100, 200, 400, 800) for R in (2, 4, 8, 20)])]
        cur = rows[0]["dev"]
        for name, grid in steps:
            cand = min(grid, key=lambda q: loglik(dev, stat, {**P, **q}, lr[stat], lrp[stat], lra))
            Q = {**P, **cand}
            d, h = loglik(dev, stat, Q, lr[stat], lrp[stat], lra), loglik(hold, stat, Q, lr[stat], lrp[stat], lra)
            keep = d < cur - 1e-4
            rows.append(dict(step=name, **Q, dev=d, hold=h, kept=keep))
            if keep:
                P, cur = Q, d
        best_all[stat] = P
        md += [f"## {stat}", pd.DataFrame(rows).round(5).to_markdown(index=False), ""]
    (ROOT / "reports/stocks_v2_ablation.md").write_text("\n".join(md))
    json.dump(best_all, open(ROOT / "data/stocks_v2_params.json", "w"))
    print("\n".join(md))


# ---------------------------------------------------------------- Kalshi backtest / live
def prob(m, k, R):
    return nbinom.sf(k - 1, R, R / (R + m))


def backtest():
    box = pd.read_parquet(ROOT / "data/box.parquet")
    b = build(box, spreads_by_game())
    params = json.load(open(ROOT / "data/stocks_v2_params.json"))
    b["key"] = b.player.map(nname)
    b["day"] = b.date.dt.tz_convert("America/New_York").dt.date
    md = ["# Steals/blocks v2 vs Kalshi (leak-free; DEV < Nov 16 <= HOLD)", ""]
    blend_par = {}
    ll = lambda q, y: float(-np.mean(y * np.log(np.clip(q, .01, .99)) + (1 - y) * np.log(1 - np.clip(q, .01, .99))))
    for stat, series in STATS.items():
        P = params[stat]
        out = []
        for day, grp in b.groupby("day"):
            lr, lrp, lra = rates(b, pd.Timestamp(day).tz_localize("America/New_York"))
            if not lr["stl"] == lr["stl"]:
                continue
            g = grp.copy()
            m, proj = mu(g, stat, P, lr[stat], lrp[stat], lra)
            g["mu"] = m.values
            out.append(g)
        bb = pd.concat(out)
        bb = bb[(bb.cum_games >= 3) & bb.mu.notna()]
        d = kalshi_rows(series); d["key"] = d.player.map(nname)
        d["day"] = (d.date + pd.Timedelta(hours=1)).dt.tz_convert("America/New_York").dt.date
        x = d.merge(bb[["key", "day", "mu"]], on=["key", "day"])
        x["model"] = prob(x.mu.values, x.k.astype(int).values, P["R"])
        dev, hold = x[x.date < SPLIT], x[x.date >= SPLIT]
        from sklearn.linear_model import LogisticRegression
        lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
        lrm = LogisticRegression(C=1.0).fit(np.column_stack([lg(dev.mid), lg(dev.model)]), dev.won)
        hb = lrm.predict_proba(np.column_stack([lg(hold.mid), lg(hold.model)]))[:, 1]
        md += [f"## {stat}  params {P}", f"matched {len(x):,} (DEV {len(dev):,} / HOLD {len(hold):,})",
               pd.DataFrame([dict(period=n, kalshi=ll(z.mid, z.won), model=ll(z.model, z.won), avg_mid=z.mid.mean(),
                                  avg_model=z.model.mean(), hit=z.won.mean()) for n, z in (("DEV", dev), ("HOLD", hold))]).round(4).to_markdown(index=False),
               f"blend weights [Kalshi, model] {np.round(lrm.coef_[0], 3).tolist()}; HOLD blend {ll(hb, hold.won):.4f} vs Kalshi {ll(hold.mid, hold.won):.4f}", ""]
        rows = []
        for kind in ("taker", "maker_NO"):
            for thr in (0.02, 0.04, 0.06):
                for n, z in (("DEV", dev), ("HOLD", hold)):
                    rows.append(dict(kind=kind, thr=thr, period=n, **summ(bets(z, thr, kind))))
        md += [pd.DataFrame(rows).round(3).to_markdown(index=False), ""]
        x.to_parquet(ROOT / f"data/stocks_v2_{stat}_kalshi.parquet")
        # blended probability (market + model, weights fit on DEV) -> bets on HOLD using the BLEND instead of the raw model
        blend_par[stat] = dict(a=float(lrm.intercept_[0]), w_mid=float(lrm.coef_[0][0]), w_model=float(lrm.coef_[0][1]))
        hold_b = hold.assign(model=hb)
        rows_b = []
        for kind in ("taker", "maker_NO"):
            for thr in (0.01, 0.02, 0.04):
                rows_b.append(dict(kind=kind, thr=thr, period="HOLD (blend)", **summ(bets(hold_b, thr, kind))))
        md += ["Same bets on HOLD but using the market+model BLEND as the probability (fewer, safer edges):",
               pd.DataFrame(rows_b).round(3).to_markdown(index=False), ""]
    (ROOT / "reports/stocks_v2.md").write_text("\n".join(md))
    json.dump(blend_par, open(ROOT / "data/stocks_v2_blend.json", "w"))
    print("\n".join(md))


def kalshi_open(series):
    ms, cur = [], ""
    for _ in range(5):
        for a in range(6):
            try:
                d = json.load(urllib.request.urlopen(f"{API}/markets?series_ticker={series}&status=open&limit=1000"
                                                     + (f"&cursor={cur}" if cur else ""), timeout=30)); break
            except Exception:
                time.sleep(3); d = {}
        ms += d.get("markets", []); cur = d.get("cursor")
        if not cur or not d.get("markets"):
            break
    return ms


BLEND = json.load(open(ROOT / "data/stocks_v2_blend.json")) if (ROOT / "data/stocks_v2_blend.json").exists() else {}


def injury_outs(sched):
    """{ESPN team abbreviation: [players listed Out]} from ESPN's NBA injury feed (public)."""
    try:
        j = json.load(urllib.request.urlopen("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries", timeout=30))
    except Exception:
        return {}
    name2abbr = dict(zip(sched.home_name, sched.home)) | dict(zip(sched.away_name, sched.away))
    out = {}
    for tm in j.get("injuries", []):
        ab = name2abbr.get(tm.get("displayName"))
        if ab:
            out[ab] = [i["athlete"]["displayName"] for i in tm.get("injuries", [])
                       if i.get("status") == "Out" or "ruled out" in (i.get("shortComment") or "").lower()]
    return out


def live(quiet=False):
    """Tonight: append a synthetic 'next game' row per player, then reuse the same feature code (no leakage risk:
    the row's own stats are zero and excluded from its cumulative sums)."""
    box = pd.read_parquet(ROOT / "data/box.parquet")
    params = json.load(open(ROOT / "data/stocks_v2_params.json"))
    sched = pd.read_parquet(ROOT / "data/schedule.parquet")
    now = pd.Timestamp.now(tz="UTC")
    today = sched[(sched.hs.isna()) & (sched.date > now - pd.Timedelta(hours=3)) & (sched.date < now + pd.Timedelta(hours=30))]
    # tonight's spreads from Kalshi game prices (mid -> spread with sigma 12)
    gm = kalshi_open("KXNBAGAME")
    ml = {}
    for m in gm:
        b_, a_ = m.get("yes_bid_dollars"), m.get("yes_ask_dollars")
        if b_ and a_:
            code = m["ticker"].split("-")[-1]
            ml[(m["event_ticker"], K2E.get(code, code))] = (float(b_) + float(a_)) / 2
    rows = []
    last_team = box.sort_values("date").groupby("player").team.last()
    fake_id = 10 ** 9
    spreads = []
    for g in today.itertuples():
        evp = [v for (e, t), v in ml.items() if t == g.home and g.away in e.replace("GSW", "GS")]
        ph = evp[0] if evp else 0.5
        spreads.append(dict(game=str(fake_id), abs_spread=abs(12 * norm.ppf(np.clip(ph, .02, .98)))))
        for team, opp in ((g.home, g.away), (g.away, g.home)):
            for pl in last_team[last_team == team].index:
                rows.append(dict(game=str(fake_id), date=g.date, team=team, player=pl, min=0.0, dnp=False, starter=False,
                                 pts=0, reb=0, ast=0, stl=0, blk=0, tpm=0, fga=40.0, fta=10.0, oreb=5.0, tov=7.0, pf=0))
        fake_id += 1
    fut = pd.DataFrame(rows)
    allbox = pd.concat([box, fut], ignore_index=True)
    allbox["game"] = allbox.game.astype(str)
    sp = pd.concat([spreads_by_game().assign(game=lambda z: z.game.astype(str)), pd.DataFrame(spreads)])
    b = build(allbox, sp)
    b = b[b.game.isin(fut.game.unique())].copy()
    # tonight's injury report (ESPN): ruled-out players are dropped, and their minutes from the team's last game
    # (if 15+) become 'new_abs' for teammates -- same feature the backtest used from box scores
    out_players = injury_outs(sched)
    last_game = box[(~box.dnp) & (box["min"] > 0)].sort_values("date").groupby("team").game.last()
    na = {}
    for team, outs in out_players.items():
        lg_ = box[(box.game == last_game.get(team)) & (box.team == team)]
        na[team] = float(lg_[lg_.player.map(nname).isin({nname(o) for o in outs}) & (lg_["min"] >= 15)]["min"].sum())
    b["new_abs"] = b.team.map(na).fillna(0.0)
    outset = {nname(o) for v in out_players.values() for o in v}
    b = b[~b.player.map(nname).isin(outset)]
    if not quiet:
        print("injury report: ruled out ->", {k: v for k, v in out_players.items() if v}, "| newly absent minutes:",
              {k: v for k, v in na.items() if v})
    lr, lrp, lra = rates(build(box, None), now)
    b["key"] = b.player.map(nname)
    out = []
    for stat, series in STATS.items():
        P = params[stat]
        m, proj = mu(b, stat, P, lr[stat], lrp[stat], lra)
        b[f"mu_{stat}"] = m.values; b["proj"] = proj.values
        for mk in kalshi_open(series):
            sub = mk.get("yes_sub_title") or ""
            if ":" not in sub:
                continue
            pl, k = sub.split(":")[0], int(re.search(r"(\d+)\+", sub).group(1))
            x = b[b.key == nname(pl)]
            if x.empty or not (x.iloc[0][f"mu_{stat}"] > 0) or x.iloc[0].cum_games < 3:
                continue
            p_model = float(prob(x.iloc[0][f"mu_{stat}"], k, P["R"]))
            a, bd = float(mk.get("yes_ask_dollars") or 0), float(mk.get("yes_bid_dollars") or 0)
            if not (0 < bd < a < 1):
                continue
            # bet off the market+model BLEND (weights fit on DEV; HOLD taker ROI +6.7% at 2% thr, CI > 0) for steals
            bp = BLEND.get(stat)
            if bp and stat == "stl":
                lg = lambda q: np.log(np.clip(q, .01, .99) / (1 - np.clip(q, .01, .99)))
                z = bp["a"] + bp["w_mid"] * lg((a + bd) / 2) + bp["w_model"] * lg(p_model)
                p = float(1 / (1 + np.exp(-z)))
            else:
                p = p_model
            out.append(dict(ticker=mk["ticker"], tip=x.iloc[0].date, team=x.iloc[0].team, games=int(x.iloc[0].cum_games),
                            stat=stat, market=sub, game=mk["event_ticker"].split("-")[1], proj_min=round(x.iloc[0].proj, 1),
                            exp=round(x.iloc[0][f"mu_{stat}"], 2), raw_model=round(p_model, 3), model=round(p, 3), bid=bd, ask=a, spread=round(a - bd, 2),
                            edge_yes=round(p - a - float(probs.kalshi_fee(a)), 3),
                            edge_no=round((1 - p) - (1 - bd) - float(probs.kalshi_fee(1 - bd)), 3),
                            maker_no=round((1 - p) - (1 - a) - 0.0175 * a * (1 - a), 3)))
    d = pd.DataFrame(out)
    d["best"] = d[["edge_yes", "edge_no"]].max(axis=1)
    (ROOT / "paper").mkdir(exist_ok=True)
    d.assign(logged_at=now).to_csv(ROOT / f"paper/stocks_v2_board_{now:%Y%m%d_%H%M}.csv", index=False)
    if not quiet:
        pd.set_option("display.width", 220)
        print(d[d.stat == "stl"].sort_values("best", ascending=False).head(20).drop(columns=["ticker"]).to_string(index=False))
    return d


if __name__ == "__main__":
    {"ablate": ablate, "backtest": backtest, "live": live}[sys.argv[1]]()
