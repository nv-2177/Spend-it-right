"""Integer programme: which 1st, 2nd and 3rd posts to buy from which creators."""
import threading
import numpy as np, pandas as pd
from scipy import sparse
from scipy.optimize import milp, LinearConstraint, Bounds

RISK = {"low": 1.0, "medium": 0.7, "uncertain": 0.6, "high": 0.0}
DEFAULTS = dict(budget=1_000_000, reserve=0.10, max_share=0.30, category_share=0.50, max_posts=3,
                min_creators=4, max_creators=10, decay=0.75, engagement=0.5, emerging=False, avoid_high=True,
                excluded=[], pinned=[], categories=None, low_risk_only=False, authentic_first=False, allow_unsafe=False)
STRICT = {"low": 1.0, "medium": 0.4, "uncertain": 0.4, "high": 0.0}  # when the manager asks for authentic creators first

def score(table, c):
    """Value of one post. table: index creator_id with views50, likes50, comments50, risk, fit, trend, emerging."""
    e = table.likes50 + 5 * table.comments50
    v = c["engagement"] * e / e.mean() + (1 - c["engagement"]) * table.views50 / table.views50.mean()
    r = table.risk.map(STRICT if c.get("authentic_first") else RISK)
    if not c["avoid_high"]:
        r = r.replace(0.0, 0.5)
    m = np.where(c["emerging"] & table.emerging, 1.25, 1.0)
    return v * r * table.fit * table.trend * m

def rupees(x):
    """Indian digit grouping: 1000000 -> ₹10,00,000."""
    s = str(int(round(x)))
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        head, tail = head[:-2], head[-2:] + "," + tail
    return "₹" + (head + "," + tail if head else tail)

SOLVER = threading.Lock()  # one native solve at a time, whoever calls

def solve_programme(objective, **limits):
    """SciPy's integer solver with a short limit, then a long one: running out of time must never read as "no plan exists"."""
    for seconds in (0.8, 30):
        with SOLVER:
            res = milp(objective, options={"time_limit": seconds, "mip_rel_gap": 0.003}, **limits)
        if res.x is not None or res.status != 1:  # 1: stopped at the limit
            break
    return res

def _programme(t, s, c, feasibility_only=False):
    """Solve the integer programme over creators t. Returns (result, creators used)."""
    B, pinned = c["budget"], list(c["pinned"])
    # Keep the programme small: best by value, best per rupee and the cheapest are the only real candidates.
    keep = s.nlargest(150).index.union((s / t.price).nlargest(150).index).union(s.index.intersection(pinned))
    for _, group in t.groupby("category"):
        keep = keep.union(group.price.nsmallest(c["min_creators"] + 2).index)
    t, s = t.loc[keep], s.loc[keep]
    n, K = len(t), c["max_posts"]
    price = np.repeat(t.price.to_numpy(), K)
    gain = (s.to_numpy()[:, None] * c["decay"] ** np.arange(K)).ravel()
    per = sparse.kron(sparse.eye(n), np.ones((1, K)), format="csr")
    first = np.zeros(n * K); first[::K] = 1
    cons = [LinearConstraint(price[None, :], -np.inf, B * (1 - c["reserve"]) + 1e-6),
            LinearConstraint(per.multiply(price).tocsr(), -np.inf, c["max_share"] * B + 1e-6),  # total per creator
            LinearConstraint(first[None, :], min(c["min_creators"], c["max_creators"]), c["max_creators"])]
    if not c["categories"] or len(c["categories"]) > 1:
        for cat in t.category.unique():
            cons.append(LinearConstraint((price * np.repeat((t.category == cat).to_numpy(), K))[None, :], -np.inf, c["category_share"] * B + 1e-6))
    if K > 1:  # a later post only after the earlier one
        step = sparse.diags([-np.ones(K - 1), np.ones(K - 1)], [0, 1], shape=(K - 1, K))
        cons.append(LinearConstraint(sparse.kron(sparse.eye(n), step, format="csr"), -np.inf, 0))
    lb = np.zeros(n * K)
    for cid in pinned:
        lb[t.index.get_loc(cid) * K] = 1
    res = solve_programme(np.zeros(n * K) if feasibility_only else -gain, constraints=cons, integrality=np.ones(n * K),
                          bounds=Bounds(lb, 1))
    return res, (t, s, gain)

def _feasible(t, s, c, budget):
    c = {**c, "budget": budget}
    keep = t.price <= c["max_share"] * budget + 1e-6
    if not keep.any() or any(p not in t.index[keep] for p in c["pinned"]):
        return False
    return _programme(t[keep], s[keep], c, feasibility_only=True)[0].x is not None

def smallest_budget(t, s, c):
    """Smallest whole-rupee budget with any valid plan. Every spending limit grows with the budget."""
    if not _feasible(t, s, c, 10**10):
        return None
    lo, hi = 0, 1
    while not _feasible(t, s, c, hi):
        lo, hi = hi, hi * 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if _feasible(t, s, c, mid) else (mid, hi)
    return hi

def _eligible(table, c):
    """Creators allowed by the category, risk and exclusion filters, with the value of one post."""
    t = table[~table.index.isin(c["excluded"])]
    if c["categories"]:
        t = t[t.category.isin(c["categories"])]
    if c["low_risk_only"]:
        t = t[t.risk == "low"]
    if "unsafe" in t and not c["allow_unsafe"]:
        t = t[(t.unsafe.str.len() == 0) | t.index.isin(c["pinned"])]
    if t.empty:
        return t, None
    s = score(t, c)
    return t[s > 0], s[s > 0]

def minimum_budget(table, constraints):
    c = {**DEFAULTS, **constraints}
    t, s = _eligible(table, c)
    return None if t.empty else smallest_budget(t, s, c)

def why_blocked(t, s, c):
    """Name the limit that stops a plan, with its numbers. t holds every eligible creator."""
    B, cap, spendable = c["budget"], c["max_share"] * c["budget"], c["budget"] * (1 - c["reserve"])
    need = min(c["min_creators"], c["max_creators"])
    pinned = t.price.reindex(c["pinned"])
    cheapest = t.price.min()
    if len(c["pinned"]) > c["max_creators"]:
        why = f"You pinned {len(c['pinned'])} creators, but the limit is {c['max_creators']} creators."
    elif len(t) < need:
        why = f"Only {len(t)} creators are eligible, but the plan needs at least {need} creators."
    elif cheapest > cap:
        why = (f"Per-creator cap: one creator may take at most {c['max_share']:.0%} of {rupees(B)} = {rupees(cap)}, "
               f"but the cheapest eligible post costs {rupees(cheapest)}.")
    elif (pinned > cap).any():
        why = (f"Per-creator cap: a pinned creator charges {rupees(pinned.max())} a post, above "
               f"{c['max_share']:.0%} of {rupees(B)} = {rupees(cap)}.")
    elif (floor := t.price[t.price <= cap].nsmallest(need).sum()) > spendable or (t.price <= cap).sum() < need:
        why = (f"Minimum creators: the plan needs at least {need} creators, each within {rupees(cap)} "
               f"({c['max_share']:.0%} per creator). Only {(t.price <= cap).sum()} fit that cap, and only {rupees(spendable)} "
               f"can be spent after the {c['reserve']:.0%} reserve" + (f"; the {need} cheapest cost {rupees(floor)}." if (t.price <= cap).sum() >= need else "."))
    else:
        why = (f"The limits cannot all be met at {rupees(B)}: {need} to {c['max_creators']} creators, "
               f"{c['max_share']:.0%} per creator, {c['category_share']:.0%} per category, {c['reserve']:.0%} reserve"
               + (f", {len(c['pinned'])} pinned." if c["pinned"] else "."))
    least = smallest_budget(t, s, c)
    why += f" The smallest budget that works is {rupees(least)}." if least else " No budget works with these limits."
    return {"ok": False, "why": why, "min_budget": least}

def solve(table, constraints):
    c = {**DEFAULTS, **constraints}
    t, s = _eligible(table, c)
    if t.empty:
        return {"ok": False, "why": "No creator is left after the category, risk and exclusion filters.", "min_budget": None}
    if any(p not in t.index for p in c["pinned"]):
        return {"ok": False, "why": "A pinned creator is excluded, outside the categories or held back for risk or unsafe content. Unpin them to continue.",
                "min_budget": None}
    fits = t.price <= c["max_share"] * c["budget"] + 1e-6
    res = None
    if fits.any() and all(p in t.index[fits] for p in c["pinned"]):
        res, (used, values, gain) = _programme(t[fits], s[fits], c)
    if res is None or res.x is None:
        return why_blocked(t, s, c)
    x = np.round(res.x).reshape(len(used), c["max_posts"])
    posts = pd.Series(x.sum(1).astype(int), index=used.index)
    posts = posts[posts > 0]
    return {"ok": True, "posts": posts.to_dict(), "spend": float((posts * used.price[posts.index]).sum()),
            "score": float(gain @ x.ravel()), "constraints": c}

def simulate(table, posts, n=4000, rho=0.5, seed=0):
    """Campaign total ranges with a shared shock per creator. Posts of one creator move together."""
    rng = np.random.default_rng(seed)
    z = [-1.2816, 0, 1.2816]
    total = {k: np.zeros(n) for k in ("views", "likes", "comments")}
    for cid, k in posts.items():
        shared = rng.standard_normal(n)
        for _ in range(k):
            u = np.sqrt(rho) * shared + np.sqrt(1 - rho) * rng.standard_normal(n)
            for name in total:
                q = np.log1p([table.at[cid, f"{name}{p}"] for p in (10, 50, 90)])
                total[name] += np.expm1(np.interp(u, z, q))
    return {k: [int(np.percentile(v, p)) for p in (10, 50, 90)] for k, v in total.items()}

def greedy(table, order, c):
    """Simple strategy used for comparison: buy down a ranked list under the same spending limits."""
    bought, spent, B = {}, 0.0, c["budget"]
    for _ in range(c["max_posts"]):
        for cid in order:
            price = table.price[cid]
            if cid not in bought and len(bought) >= c["max_creators"]:
                continue
            if spent + price <= B * (1 - c["reserve"]) and (bought.get(cid, 0) + 1) * price <= B * c["max_share"]:
                bought[cid] = bought.get(cid, 0) + 1
                spent += price
    return bought
