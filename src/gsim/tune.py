"""Tune share_gamma / alpha_t / alpha_c / eff_sd / other_min on 2025 DEV games by CRPS on rotation players
(players the books list: >= 2 simulated targets or >= 4 carries, plus QBs). 2026 is never used here.
  python3 src/gsim/tune.py      -> updates data/gsim_params.json
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import diag
from sim import PARAMS

def crps_score(prm, n=50):
    d, _ = diag.main(n, prm=prm, quiet=True)
    d = d[d.stat.isin(["rec", "recyds", "rshyds", "passyds"])]
    tg = d.groupby("pid").sim_mean.transform("max")
    # normalised absolute PIT miscalibration + sharpness proxy: mean |pit-0.5| should be 0.25 when calibrated
    out = {}
    for st, x in d.groupby("stat"):
        x = x[x.sim_mean > {"rec": 1.5, "recyds": 15, "rshyds": 15, "passyds": 100}[st]]
        bias = x.pit.mean() - 0.5; disp = x.pit.std() - 0.2887
        out[st] = (bias, disp, len(x))
    loss = sum(abs(b) * 2 + abs(s) for b, s, _ in out.values())
    return loss, out

def main():
    base = json.load(open(PARAMS))
    grid = []
    for gam in (1.0, 1.15, 1.3):
        for at in (40, 80, 150):
            for es in (0.0, 0.15):
                prm = dict(base, share_gamma=gam, alpha_t=at, alpha_c=min(base["alpha_c"], at), eff_sd=es)
                loss, out = crps_score(prm)
                grid.append((loss, gam, at, es, out)); print(round(loss, 4), gam, at, es, {k: (round(v[0], 3), round(v[1], 3)) for k, v in out.items()}, flush=True)
    best = min(grid, key=lambda g: g[0])
    base.update(share_gamma=best[1], alpha_t=best[2], eff_sd=best[3]); json.dump(base, open(PARAMS, "w"), indent=1)
    print("BEST", best[:4])

if __name__ == "__main__":
    main()
