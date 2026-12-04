"""Whole-game NFL simulator: every player stat for both teams comes out of ONE shared simulation.

Per simulation (N per game):
  1. Game:    home margin ~ N(spread, sd_m), total ~ N(total, sd_t)  (market numbers) -> each team's points
  2. Volume:  dropbacks, rushes = team baseline + script terms (own points, margin) + correlated noise (fitted OLS)
              targets ~ Binomial(dropbacks, team target rate)
  3. Shares:  each active player's target / carry share (exp-weighted over the team's recent games he played),
              missing players' share goes 75% to same-position teammates (the role inheritors), 25% to everyone;
              per-sim Dirichlet noise (concentration fitted on 2022-25) -> multinomial counts
  4. Plays:   every target / carry is a real past play of that player (last 120 targets / 150 carries),
              mixed with the league pool for his position when his sample is small; yards x efficiency factor
              tied to the simulated points vs the team's usual points (fitted)
  5. TDs:     offensive TDs drawn from the empirical P(TDs | team points); pass/rush split by team rate;
              given to players in proportion to simulated touches x their red-zone usage
  6. QB:      passing yards = sum of receiving yards, completions = receptions, passing TDs = receiving TDs
Fit:  python3 src/gsim/sim.py fit         (uses 2022-2025 only)  -> data/gsim_params.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
from data import pbp, snaps  # noqa: E402

PARAMS = ROOT / "data/gsim_params.json"
HL = 4.0            # half-life (team games) for volume / shares
NPOOL_T, NPOOL_C, K_SHRINK = 120, 150, 40


# ---------------------------------------------------------------- play tables
def plays(p=None):
    p = pbp() if p is None else p
    p = p[p.two_point_attempt != 1].copy()
    p["game_date"] = pd.to_datetime(p.game_date)
    p["is_db"] = (p.pass_attempt == 1) & (p.qb_spike != 1)
    p["is_tgt"] = p.is_db & (p.sack != 1) & p.receiver_player_id.notna()
    p["is_rush"] = (p.rush_attempt == 1) & (p.qb_kneel != 1) & p.rusher_player_id.notna()
    p["rz"] = p.yardline_100 <= 10
    return p


def positions():
    pl = pd.read_parquet(ROOT / "data/players.parquet")[["gsis_id", "pfr_id", "display_name", "position"]]
    return pl


def team_games(p):
    g = p.groupby(["game_id", "season", "week", "game_date", "posteam", "defteam"]).agg(
        db=("is_db", "sum"), tgt=("is_tgt", "sum"), rush=("is_rush", "sum"),
        rec_td=("pass_touchdown", lambda s: int(((s == 1)).sum())),
        rush_td=("rush_touchdown", lambda s: int(((s == 1)).sum())),
        yds=("yards_gained", "sum")).reset_index()
    sc = p.groupby("game_id").agg(home=("home_team", "first"), hs=("home_score", "max"), as_=("away_score", "max")).reset_index()
    g = g.merge(sc, on="game_id")
    g["pts"] = np.where(g.posteam == g.home, g.hs, g.as_)
    g["opp_pts"] = np.where(g.posteam == g.home, g.as_, g.hs)
    g["margin"] = g.pts - g.opp_pts
    g["plays"] = g.db + g.rush
    g["ypp"] = g.yds / g.plays.clip(lower=1)
    g["off_td"] = g.rec_td + g.rush_td
    return g.sort_values(["game_date", "game_id"]).reset_index(drop=True)


def ew(x, hl=HL):
    x = np.asarray(x, float)
    if len(x) == 0:
        return np.nan
    w = 0.5 ** (np.arange(len(x))[::-1] / hl)
    return float((w * x).sum() / w.sum())


def team_base(tg, team, before, n=10):
    h = tg[(tg.posteam == team) & (tg.game_date < before)].tail(n)
    if len(h) < 3:
        h = tg[(tg.game_date < before)].tail(200)
    return dict(db=ew(h.db), rush=ew(h.rush), tgt_rate=ew(h.tgt / h.db.clip(lower=1)), pts=ew(h.pts),
                ypp=ew(h.ypp), pass_td_share=(h.rec_td.sum() + 6) / (h.off_td.sum() + 10), n=len(h))


# ---------------------------------------------------------------- fitting (2022-2025)
def fit():
    p = plays(); tg = team_games(p)
    games = pd.read_csv(ROOT / "data/games.csv")
    # score sds vs closing lines
    gm = games[games.result.notna() & games.spread_line.notna() & games.season.between(2022, 2025)]
    sd_m = float(np.std(gm.result - gm.spread_line)); sd_t = float(np.std(gm.total - gm.total_line))
    rows = []
    for r in tg[tg.season.between(2022, 2025)].itertuples():
        b = team_base(tg, r.posteam, r.game_date)
        if b["n"] < 3:
            continue
        rows.append(dict(db=r.db, rush=r.rush, base_db=b["db"], base_rush=b["rush"], pts=r.pts, margin=r.margin,
                         ypp_ratio=r.ypp / b["ypp"], pts_dev=(r.pts - b["pts"]) / max(b["pts"], 7)))
    d = pd.DataFrame(rows)
    X = np.column_stack([np.ones(len(d)), d.base_db, d.pts, d.margin])
    a, *_ = np.linalg.lstsq(X, d.db, rcond=None); e1 = d.db - X @ a
    X2 = np.column_stack([np.ones(len(d)), d.base_rush, d.pts, d.margin])
    b, *_ = np.linalg.lstsq(X2, d.rush, rcond=None); e2 = d.rush - X2 @ b
    g_eff = float(np.polyfit(d.pts_dev.clip(-1.5, 2), d.ypp_ratio.clip(0.3, 2.5), 1)[0])
    # offensive TDs given points (empirical table)
    tdtab = {}
    h = tg[tg.season.between(2022, 2025)]
    for pts in range(0, 61):
        s = h[(h.pts - pts).abs() <= 1].off_td.values
        if len(s) < 20:
            s = h[(h.pts - pts).abs() <= 3].off_td.values
        tdtab[pts] = np.bincount(s.astype(int), minlength=10)[:10].tolist() if len(s) else [1] + [0] * 9
    alpha_t, alpha_c = fit_alpha(p, tg)
    prm = dict(sd_m=sd_m, sd_t=sd_t, vol_db=a.tolist(), vol_rush=b.tolist(), sd_db=float(e1.std()), sd_rush=float(e2.std()),
               rho_vol=float(np.corrcoef(e1, e2)[0, 1]), g_eff=g_eff, tdtab=tdtab, alpha_t=alpha_t, alpha_c=alpha_c)
    json.dump(prm, open(PARAMS, "w"), indent=1)
    print({k: v for k, v in prm.items() if k != "tdtab"})


def fit_alpha(p, tg):
    """Dirichlet concentration of per-game target / carry shares around the pre-game EW share (Dirichlet-multinomial ML)."""
    from scipy.special import gammaln
    out = []
    for kind, col, cnt in (("tgt", "receiver_player_id", "is_tgt"), ("rush", "rusher_player_id", "is_rush")):
        q = p[p[cnt] & p.season.between(2023, 2025)]
        pc = q.groupby(["game_id", "game_date", "posteam", col]).size().rename("n").reset_index().sort_values("game_date")
        samples = []
        for team, tq in pc.groupby("posteam"):
            gids = tq.drop_duplicates("game_id").game_id.tolist()
            for i in range(6, len(gids), 3):            # subsample games for speed
                prev = tq[tq.game_id.isin(gids[max(0, i - 8):i])]
                cur = tq[tq.game_id == gids[i]]
                tot_prev = prev.groupby("game_id").n.sum()
                sh = prev.assign(s=prev.n / prev.game_id.map(tot_prev)).groupby(col).s.mean()
                sh = sh[sh.index.isin(cur[col])]
                if len(sh) < 2:
                    continue
                c = cur.set_index(col).n.reindex(sh.index).values
                s = sh.values / sh.values.sum()
                samples.append((s, c))
        best = None
        for al in (3, 5, 8, 12, 16, 20, 25, 30, 40, 60, 100, 150, 250, 400, 1000):
            ll = 0.0
            for s, c in samples:
                A = al * s; n = c.sum()
                ll += gammaln(al) - gammaln(n + al) + (gammaln(c + A) - gammaln(A)).sum()
            if best is None or ll > best[1]:
                best = (al, ll)
        out.append(float(best[0]))
    return out


# ---------------------------------------------------------------- per-game simulation
class Sim:
    def __init__(self, p=None, prm=None):
        self.p = plays(p)
        self.tg = team_games(self.p)
        self.prm = prm or json.load(open(PARAMS))
        pos = positions()
        self.pos = dict(zip(pos.gsis_id, pos.position))
        self.name = dict(zip(pos.gsis_id, pos.display_name))
        self.pfr2gsis = dict(zip(pos.pfr_id, pos.gsis_id))

    def shares(self, team, before, actives, kind):
        col, cnt = ("receiver_player_id", "is_tgt") if kind == "tgt" else ("rusher_player_id", "is_rush")
        h = self.p[(self.p.posteam == team) & (self.p.game_date < before)]
        gids = h.drop_duplicates("game_id").sort_values("game_date").game_id.tolist()[-10:]
        h = h[h.game_id.isin(gids)]
        tot = h[h[cnt]].groupby("game_id").size().reindex(gids).fillna(0)
        cnts = h[h[cnt]].groupby([col, "game_id"]).size().unstack(fill_value=0).reindex(columns=gids, fill_value=0)
        played = self.played.get(team, {})
        rz = h[h[cnt] & h.rz].groupby(col).size(); allc = h[h[cnt]].groupby(col).size()
        team_rz_rate = rz.sum() / max(allc.sum(), 1)
        sh, rzf = {}, {}
        for pid, row in cnts.iterrows():
            gp = [g for g in gids if g in played.get(pid, set()) or row[g] > 0]   # snaps-based
            if not gp:
                continue
            s = (row[gp] / tot[gp].clip(lower=1)).values
            sh[pid] = ew(s)
            exp_rz = allc.get(pid, 0) * team_rz_rate
            rzf[pid] = (rz.get(pid, 0) + 3) / (exp_rz + 3)
        act = {k: v for k, v in sh.items() if k in actives}
        missing = sum(v for k, v in sh.items() if k not in actives and v >= 0.04 and self.recent(team, k, before))
        if missing > 0 and act:
            mpos = {}
            for k, v in sh.items():
                if k not in actives and v >= 0.04 and self.recent(team, k, before):
                    mpos[self.pos.get(k, "WR")] = mpos.get(self.pos.get(k, "WR"), 0) + v
            for ps, m in mpos.items():
                same = {k: v for k, v in act.items() if self.pos.get(k) == ps}
                tot_same = sum(same.values())
                for k in act:
                    act[k] += 0.25 * m * act[k] / sum(act.values())
                    if tot_same > 0 and k in same:
                        act[k] += 0.75 * m * same[k] / tot_same
        gam = self.prm.get("share_gamma", 1.0)
        if act and gam != 1.0:      # concentrate volume on the top of the depth chart (fitted on 2025)
            tot_a = sum(act.values()); pw = {k: v ** gam for k, v in act.items()}; z = sum(pw.values())
            act = {k: tot_a * v / z for k, v in pw.items()}
        other = max(self.prm.get("other_min", 0.02), 1 - sum(act.values()))
        return act, other, {k: rzf.get(k, 1.0) for k in act}

    def recent(self, team, pid, before):
        """player was on this team's field in at least one of its last 3 games (otherwise his share is stale)."""
        g = self.tg[(self.tg.posteam == team) & (self.tg.game_date < before)].game_id.tail(3)
        return bool(set(g) & self.played.get(team, {}).get(pid, set()))

    def pool(self, pid, before, kind, pos):
        if kind == "tgt":
            q = self.p[self.p.is_tgt & (self.p.game_date < before)]
            mine = q[q.receiver_player_id == pid].tail(NPOOL_T)
            lg = q[q.receiver_player_id.map(self.pos).eq(pos)].tail(4000) if pos in ("WR", "TE", "RB") else q.tail(4000)
            cols = ["receiving_yards", "complete_pass"]
        else:
            q = self.p[self.p.is_rush & (self.p.game_date < before)]
            mine = q[q.rusher_player_id == pid].tail(NPOOL_C)
            lg = q[q.rusher_player_id.map(self.pos).eq(pos)].tail(4000)
            if len(lg) < 200:
                lg = q.tail(4000)
            cols = ["rushing_yards"]
        m = mine[cols].fillna(0).values; l = lg[cols].fillna(0).values
        return m, l, len(mine) / (len(mine) + K_SHRINK)

    def set_played(self, before):
        """games each player was ON THE FIELD for his team (offensive snaps > 0, nflverse snap counts) before `before`.
        Using touches instead would average a backup's share only over games he was targeted -> inflated shares."""
        if getattr(self, "_played_key", None) == before:
            return
        if not hasattr(self, "_snap_pl"):
            sn = snaps(); sn = sn[(sn.offense_snaps > 0) & sn.game_id.notna()]
            sn = sn.assign(gsis=sn.pfr_player_id.map(self.pfr2gsis)).dropna(subset=["gsis"])
            gd = self.p.drop_duplicates("game_id").set_index("game_id").game_date
            sn = sn[sn.game_id.isin(gd.index)].assign(date=lambda x: x.game_id.map(gd))
            # snap-count team codes follow nflverse (LA, JAX, ...) like pbp
            self._snap_pl = sn[["team", "gsis", "game_id", "date"]]
        q = self._snap_pl[self._snap_pl.date < before]
        pl = {}
        for (team, pid), gs in q.groupby(["team", "gsis"]).game_id:
            pl.setdefault(team, {}).setdefault(pid, set()).update(gs)
        # fall back to touches for any game missing from snap data
        q2 = self.p[(self.p.game_date < before) & ~self.p.game_id.isin(set(q.game_id))]
        for col in ("receiver_player_id", "rusher_player_id", "passer_player_id"):
            for (team, pid), gs in q2[q2[col].notna()].groupby(["posteam", col]).game_id:
                pl.setdefault(team, {}).setdefault(pid, set()).update(gs)
        self.played, self._played_key = pl, before

    def draw_plays(self, rng, counts, m, l, w, mult):
        N = len(counts); K = max(int(counts.max()), 1)
        use_m = (rng.random((N, K)) < w) if len(m) else np.zeros((N, K), bool)
        im = rng.integers(0, max(len(m), 1), (N, K)); il = rng.integers(0, len(l), (N, K))
        vals = np.where(use_m[..., None], (m[im] if len(m) else l[il]), l[il])
        mask = np.arange(K)[None, :] < counts[:, None]
        return vals, mask

    def game(self, home, away, spread, total, date, actives, qbs=None, N=20000, seed=0):
        """spread = home expected margin (nflverse convention, + = home favoured). actives: set of gsis ids playing.
        qbs: {team: gsis_id} starting QB (else most recent passer). Returns {pid: {stat: array}} and team arrays."""
        prm, rng = self.prm, np.random.default_rng(seed)
        date = pd.Timestamp(date); self.set_played(date)
        M = rng.normal(spread, prm["sd_m"], N); T = rng.normal(total, prm["sd_t"], N)
        pts = {home: np.clip((T + M) / 2, 0, 60), away: np.clip((T - M) / 2, 0, 60)}
        exp_pts = {home: (total + spread) / 2, away: (total - spread) / 2}
        out, teams = {}, {}
        cumtd = np.cumsum(np.array([prm["tdtab"][str(i)] for i in range(61)], float), 1)
        cumtd /= cumtd[:, -1:]
        for team, opp in ((home, away), (away, home)):
            b = team_base(self.tg, team, date)
            mg = pts[team] - pts[opp]
            z1 = rng.standard_normal(N); z2 = prm["rho_vol"] * z1 + np.sqrt(1 - prm["rho_vol"] ** 2) * rng.standard_normal(N)
            a, c = prm["vol_db"], prm["vol_rush"]
            db = np.clip(np.rint(a[0] + a[1] * b["db"] + a[2] * pts[team] + a[3] * mg + prm["sd_db"] * z1), 12, 75).astype(int)
            ru = np.clip(np.rint(c[0] + c[1] * b["rush"] + c[2] * pts[team] + c[3] * mg + prm["sd_rush"] * z2), 6, 55).astype(int)
            tgt = rng.binomial(db, np.clip(b["tgt_rate"], 0.75, 0.97))
            eff = np.clip(1 + prm["g_eff"] * (pts[team] - b["pts"]) / max(b["pts"], 7), 0.4, 2.2)
            # TDs from points
            ip = np.clip(np.rint(pts[team]), 0, 60).astype(int)
            tds = (rng.random(N)[:, None] > cumtd[ip]).sum(1)
            pass_tds = rng.binomial(tds, np.clip(b["pass_td_share"], 0.35, 0.8)); rush_tds = tds - pass_tds
            res = {}
            for kind, n_team, alpha in (("tgt", tgt, prm["alpha_t"]), ("rush", ru, prm["alpha_c"])):
                sh, other, rzf = self.shares(team, date, actives, kind)
                ids = list(sh)
                vec = np.array([sh[k] for k in ids] + [other]); vec = vec / vec.sum()
                G = rng.gamma(alpha * vec, 1.0, (N, len(vec))); P = G / G.sum(1, keepdims=True)
                left = n_team.copy(); rem = np.ones(N); cnt = {}
                for j, k in enumerate(ids):
                    pj = np.clip(P[:, j] / np.clip(rem, 1e-9, None), 0, 1)
                    cnt[k] = rng.binomial(left, pj); left = left - cnt[k]; rem = rem - P[:, j]
                for k in ids:
                    m, l, w = self.pool(k, date, kind, self.pos.get(k, "WR"))
                    vals, mask = self.draw_plays(rng, cnt[k], m, l, w, eff)
                    r = res.setdefault(k, dict(tgt=np.zeros(N, int), rec=np.zeros(N, int), recyds=np.zeros(N), car=np.zeros(N, int),
                                               rshyds=np.zeros(N), rec_td=np.zeros(N, int), rush_td=np.zeros(N, int)))
                    if kind == "tgt":
                        es = prm.get("eff_sd", 0.0)
                        pe = np.exp(es * rng.standard_normal(N) - es ** 2 / 2)[:, None]
                        y = vals[..., 0] * np.where(vals[..., 0] > 0, eff[:, None] * pe, 1.0)
                        r["tgt"] = cnt[k]; r["rec"] = (vals[..., 1] * mask).sum(1).astype(int); r["recyds"] = (y * mask).sum(1)
                    else:
                        es = prm.get("eff_sd", 0.0)
                        pe = np.exp(es * rng.standard_normal(N) - es ** 2 / 2)[:, None]
                        y = vals[..., 0] * np.where(vals[..., 0] > 0, eff[:, None] * pe, 1.0)
                        r["car"] = cnt[k]; r["rshyds"] = (y * mask).sum(1)
                    r.setdefault("rzf_" + kind, rzf[k])
            # allocate TDs
            ids = list(res)
            for kind, ntd, key, td_key in (("tgt", pass_tds, "tgt", "rec_td"), ("rush", rush_tds, "car", "rush_td")):
                W = np.column_stack([res[k][key] * res[k].get("rzf_" + kind, 1.0) for k in ids] + [np.full(N, 0.3)])
                W = W / W.sum(1, keepdims=True)
                cum = np.cumsum(W, 1)
                for t in range(int(ntd.max()) if len(ntd) else 0):
                    on = ntd > t
                    pick = (rng.random(N)[:, None] > cum).sum(1)
                    for j, k in enumerate(ids):
                        res[k][td_key] += (on & (pick == j)).astype(int)
            # QB
            qb = (qbs or {}).get(team) or self.last_qb(team, date)
            rq = res.setdefault(qb, dict(tgt=np.zeros(N, int), rec=np.zeros(N, int), recyds=np.zeros(N), car=np.zeros(N, int),
                                         rshyds=np.zeros(N), rec_td=np.zeros(N, int), rush_td=np.zeros(N, int)))
            rq["passyds"] = sum(res[k]["recyds"] for k in res if k != qb) + (rq["recyds"] if False else 0)
            rq["passcomp"] = sum(res[k]["rec"] for k in res if k != qb)
            rq["passtd"] = pass_tds; rq["passatt"] = db
            for k in res:
                res[k]["td"] = res[k]["rec_td"] + res[k]["rush_td"]
                res[k]["rryds"] = res[k]["recyds"] + res[k]["rshyds"]
                res[k]["team"] = team
            out.update(res); teams[team] = dict(pts=pts[team], db=db, rush=ru, tgt=tgt, tds=tds)
        return out, teams

    def last_qb(self, team, before):
        q = self.p[(self.p.posteam == team) & (self.p.game_date < before) & self.p.is_db & self.p.passer_player_id.notna()]
        last = q[q.game_id == q.game_id.iloc[-1]]
        return last.passer_player_id.value_counts().index[0]


if __name__ == "__main__":
    if sys.argv[1] == "fit":
        fit()
