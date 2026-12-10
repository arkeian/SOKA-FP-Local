"""GBO-DLNS v2: Gray-Box Bayesian Identification + Hybrid SA-LNS-VND
+ Compliance-Preserving Dual-Track True-Oracle Polish.

Four modules:
1. Surrogate     : Fast 1/2-PE queue physics, calibrated per-task Fisher SLA risk (auto-exact
                   when rel_val < 0.004), unified Moore-Hodgson ordering, O(1) CDF VM sampling.
2. GrayBoxID     : Log-space Levenberg-Marquardt joint (L_hat, mips_hat) identifier with 36-obs
                   backtracking line search, fast clean-vs-noisy MIPS screen (overdetermined-only),
                   and calibrated Fisher posterior std sigma_i.
3. hybrid_search : O(1) incremental 3-phase SA + Atomic LNS Ruin-and-Recreate + Full Deterministic
                   VND (Moore-Hodgson sweep, late-task relocate/swap, bottleneck & cost polish).
4. solve         : Checkpoint-aligned wave schedule (10/25/50% FE) with pre-cp10 tight-tier polish,
                   multi-track compliance search, and compliance-preserving True-Oracle Polish.
"""
import os
for _v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_v] = '1'

import bisect, json, math, random, sys, time
import numpy as np
from soka_sdk import run

_CLK = None


def start_clock(p):
    global _CLK
    _CLK = (time.monotonic(), p.cpu_limit_s / max(p.time_limit_s, 1e-9))


def clock():
    cpu = time.process_time()
    return cpu if _CLK is None else max(cpu, (time.monotonic() - _CLK[0]) * _CLK[1])


def _cdf(ws):
    c, a = [], 0.0
    for w in ws:
        a += w
        c.append(a)
    return c


def insert_edd(q, i, dl):
    if dl is None:
        return q + [i]
    di, lo, hi = dl[i], 0, len(q)
    while lo < hi:
        mid = (lo + hi) >> 1
        if (dl[q[mid]], q[mid]) < (di, i): lo = mid + 1
        else: hi = mid
    return q[:lo] + [i] + q[lo:]


def queues_to_sol(qs, n):
    a, pr = [0] * n, [0] * n
    for j, q in enumerate(qs):
        for pos, i in enumerate(q):
            a[i], pr[i] = j, pos
    return a, pr


class Surrogate:
    """Fast incremental surrogate with calibrated Fisher risk & unified Moore-Hodgson."""
    def __init__(self, p, sigma=0.35):
        self.n, self.m = p.n, p.m
        self.pes, self.mips, self.rate = list(p.pes), list(p.mips), list(p.rate)
        self.L = list(p.est_length)
        self.dl = list(p.deadline) if p.deadline is not None else None
        self.eligible = [p.eligible_vms(i) for i in range(self.n)]
        self.elig_sets = [set(e) for e in self.eligible]
        w, b = p.weights, p.bounds
        self.Mn = b['makespan_norm']
        self.wM, self.wC, self.wI = w['makespan'] / self.Mn, w['cost'] / b['cost_norm'], w['imbalance']
        self.base_wSt = (w.get('sla', 0.0) / self.n / self.Mn) if self.dl is not None else 0.0
        self.base_wSl = (w.get('sla', 0.0) / self.n) if self.dl is not None else 0.0
        self.wSt, self.wSl = self.base_wSt, self.base_wSl
        self.wR = w.get('response', 0.0) / self.n / self.Mn
        self.base_lam = self.lam = w.get('lambda', 3.0)
        self.D, self.Cmax = p.constraints.get('deadline_s'), p.constraints.get('cost_max')
        tmap, self.elig_tiers, self.t_tier = {}, [], [0] * self.n
        for i, el in enumerate(self.eligible):
            k = tuple(el)
            if k not in tmap:
                tmap[k] = len(self.elig_tiers)
                self.elig_tiers.append(el)
            self.t_tier[i] = tmap[k]
        self.sig_vec = [float(sigma)] * self.n
        self.sigma = 1.0 if sigma > 0.0 else 0.0
        self.default_sig = self.sigma
        self._rebuild_tables()
        self.set_params(self.L, self.mips, self.sig_vec, self.sigma)

    def _rebuild_tables(self):
        self.cost_rate = [self.rate[j] / self.mips[j] for j in range(self.m)]
        ew = [c * c for c in self.cost_rate]
        cw = [1.0 / (c * c + 1e-18) for c in self.cost_rate]
        fw = [x * x for x in self.mips]
        self.exp_c, self.cheap_c, self.fast_c = _cdf(ew), _cdf(cw), _cdf(fw)
        self.tiers = [(el, _cdf([cw[v] for v in el]), _cdf([fw[v] for v in el])) for el in self.elig_tiers]

    def set_params(self, L, mips=None, sig_vec=None, sigma=1.0):
        self.L = [float(x) for x in L]
        if mips is not None:
            self.mips = [float(x) for x in mips]
            self._rebuild_tables()
        self.et = [[self.L[i] / self.mips[j] for i in range(self.n)] for j in range(self.m)]
        if sig_vec is not None:
            self.sig_vec = [float(sig_vec)] * self.n if isinstance(sig_vec, (int, float)) else [float(x) for x in sig_vec]
        sv = self.sig_vec
        self.ve = [[(sv[i] * self.et[j][i]) ** 2 for i in range(self.n)] for j in range(self.m)]
        self.sigma = float(sigma)
        self.default_sig = float(sigma)

    def set_mode(self, sigma=None, sla_mult=1.0, lam_mult=1.0):
        self.sigma = self.default_sig if sigma is None else float(sigma)
        self.wSt = self.base_wSt * sla_mult
        self.wSl = self.base_wSl * sla_mult
        self.lam = self.base_lam * lam_mult

    def vm_stats(self, j, q):
        et, dl, pe, sig = self.et[j], self.dl, self.pes[j], self.sigma
        busy = tard = late = resp = 0.0
        if pe == 1:
            t = 0.0
            if dl is None:
                for i in q: e = et[i]; t += e; busy += e; resp += t
            elif sig <= 0.0:
                for i in q:
                    e = et[i]; t += e; busy += e; resp += t; d = t - dl[i]
                    if d > 0.0:
                        tard += d
                        if d > 0.05: late += 1.0
            else:
                ve, v = self.ve[j], 0.0
                for i in q:
                    e = et[i]; t += e; busy += e; resp += t; v += ve[i]
                    sd = sig * math.sqrt(v); z = (t - dl[i] - 0.05) / (sd + 1e-9)
                    if z > -3.5:
                        if z > 4.5: late += 1.0; tard += t - dl[i] - 0.05
                        else:
                            pl = 0.5 * (1.0 + math.erf(z * 0.7071067811865475))
                            late += pl; tard += sd * (z * pl + 0.3989422804014327 * math.exp(-0.5 * z * z))
            mk = t
        else:
            f0 = f1 = 0.0
            if dl is None:
                for i in q:
                    e = et[i]; busy += e
                    if f0 <= f1: f0 += e; resp += f0
                    else: f1 += e; resp += f1
            elif sig <= 0.0:
                for i in q:
                    e = et[i]; busy += e
                    if f0 <= f1: f0 += e; t = f0
                    else: f1 += e; t = f1
                    resp += t; d = t - dl[i]
                    if d > 0.0:
                        tard += d
                        if d > 0.05: late += 1.0
            else:
                ve, v0, v1 = self.ve[j], 0.0, 0.0
                for i in q:
                    e = et[i]; busy += e
                    if f0 <= f1: f0 += e; t = f0; v0 += ve[i]; vv = v0
                    else: f1 += e; t = f1; v1 += ve[i]; vv = v1
                    resp += t; sd = sig * math.sqrt(vv); z = (t - dl[i] - 0.05) / (sd + 1e-9)
                    if z > -3.5:
                        if z > 4.5: late += 1.0; tard += t - dl[i] - 0.05
                        else:
                            pl = 0.5 * (1.0 + math.erf(z * 0.7071067811865475))
                            late += pl; tard += sd * (z * pl + 0.3989422804014327 * math.exp(-0.5 * z * z))
            mk = f0 if f0 >= f1 else f1
        return (mk, busy * self.rate[j], busy / pe, tard, late, resp)

    def order_vm(self, j, q):
        st = self.vm_stats(j, q)
        if self.dl is None or len(q) <= 1 or st[4] <= 0.005:
            return q, st
        et, dl, pe = self.et[j], self.dl, self.pes[j]
        edd = sorted(q, key=lambda i: (dl[i], et[i], i))
        f, cores, delayed = [0.0] * pe, [[] for _ in range(pe)], []
        for i in edd:
            c = 0 if (pe == 1 or f[0] <= f[1]) else 1
            f[c] += et[i]; cores[c].append(i)
            if f[c] > dl[i] + 0.05:
                mi = max(range(len(cores[c])), key=lambda x: et[cores[c][x]])
                rem = cores[c].pop(mi); f[c] -= et[rem]; delayed.append(rem)
        on_set = {i for c in cores for i in c}
        on_list = [i for i in edd if i in on_set]
        cand = on_list + sorted(delayed, key=lambda i: (-et[i] if pe > 1 else et[i], dl[i]))
        stm = self.vm_stats(j, cand)
        return (cand, stm) if (self.wM * stm[0] + self.wSt * stm[3] + self.wSl * stm[4]) < (
            self.wM * st[0] + self.wSt * st[3] + self.wSl * st[4]) else (q, st)

    def find_late(self, qs, stats):
        if self.dl is None:
            return []
        dl, sig, out, k_sd = self.dl, self.sigma, [], 0.85 * self.sigma
        for j in range(self.m):
            if stats[j][4] <= 0.01: continue
            et, ve, pe = self.et[j], self.ve[j], self.pes[j]
            f, v = [0.0] * pe, [0.0] * pe
            for idx, i in enumerate(qs[j]):
                c = 0 if (pe == 1 or f[0] <= f[1]) else 1
                f[c] += et[i]; v[c] += ve[i]
                if f[c] + (k_sd * math.sqrt(v[c]) if sig > 0.0 else 0.0) > dl[i] + 0.05:
                    out.append((j, idx, i))
        return out

    def expected_sla(self, qs, sig_scale=1.0):
        old = self.sigma
        self.sigma = float(sig_scale)
        M = cost = tard = late = 0.0
        for j in range(self.m):
            s = self.vm_stats(j, qs[j])
            if s[0] > M: M = s[0]
            cost += s[1]; tard += s[3]; late += s[4]
        self.sigma = old
        sla = (tard / self.n / self.Mn + late / self.n) if self.dl is not None else 0.0
        pen = (max(0.0, M - self.D) / self.D if self.D else 0.0) + (max(0.0, cost - self.Cmax) / self.Cmax if self.Cmax else 0.0)
        return sla + self.base_lam * pen


def construct_bfs(mdl):
    """Best-Fit-Slack constructor: assigns tasks in EDD order to the cheapest VM that meets deadline."""
    qs, free, dl = [[] for _ in range(mdl.m)], [[0.0] * c for c in mdl.pes], mdl.dl
    v_acc = [[0.0] * c for c in mdl.pes]
    sig = mdl.sigma
    for i in sorted(range(mdl.n), key=lambda x: (dl[x] if dl else x, -mdl.L[x])):
        bj, bc, bkey, bany = -1, 0, None, None
        for j in mdl.eligible[i]:
            c = 0 if (len(free[j]) == 1 or free[j][0] <= free[j][1]) else 1
            fin = free[j][c] + mdl.et[j][i]
            if bany is None or fin < bany[0]:
                bany = (fin, j, c)
            if dl is not None:
                buf = 0.55 * sig * math.sqrt(v_acc[j][c] + mdl.ve[j][i]) if sig > 0.0 else 0.0
                if fin + buf <= dl[i] + 0.05:
                    key = (mdl.cost_rate[j], -fin)
                    if bkey is None or key < bkey:
                        bkey, bj, bc = key, j, c
        if bj < 0:
            _, bj, bc = bany
        free[bj][bc] += mdl.et[bj][i]
        v_acc[bj][bc] += mdl.ve[bj][i]
        qs[bj].append(i)
    return [mdl.order_vm(j, q)[0] for j, q in enumerate(qs)]


def construct_mct(mdl):
    """LPT-MCT constructor + Moore-Hodgson per-VM ordering: optimal makespan bin-packing + low SLA."""
    qs, free = [[] for _ in range(mdl.m)], [[0.0] * c for c in mdl.pes]
    for i in sorted(range(mdl.n), key=lambda x: -mdl.L[x]):
        bj = min(mdl.eligible[i], key=lambda j: min(free[j]) + mdl.et[j][i])
        c = 0 if (len(free[bj]) == 1 or free[bj][0] <= free[bj][1]) else 1
        free[bj][c] += mdl.et[bj][i]; qs[bj].append(i)
    if mdl.dl is not None:
        qs = [mdl.order_vm(j, sorted(q, key=lambda i: (mdl.dl[i], mdl.et[j][i], i)))[0] for j, q in enumerate(qs)]
    return qs


class GrayBoxID:
    """Log-space Levenberg-Marquardt Joint (L, MIPS) Identifier + Calibrated Fisher Sigma."""
    def __init__(self, p):
        self.n, self.m = p.n, p.m
        self.L_est = np.array(p.est_length, float)
        self.mips_nom = np.array(p.mips, float); self.inv_mips = 1.0 / self.mips_nom
        self.rate = np.array(p.rate, float)
        self.pes = np.array(p.pes, np.int64); self.inv_pes = 1.0 / self.pes.astype(float)
        self.dl = None if p.deadline is None else np.array(p.deadline, float)
        w, b = p.weights, p.bounds
        self.wM, self.wC, self.wI = w['makespan'], w['cost'], w['imbalance']
        self.wS = w.get('sla', 0.0) if self.dl is not None else 0.0
        self.wR, self.lam = w.get('response', 0.0), w.get('lambda', 3.0)
        self.Mn, self.Cn = b['makespan_norm'], b['cost_norm']
        self.D, self.Cmax = p.constraints.get('deadline_s'), p.constraints.get('cost_max')
        self.ids = np.arange(self.n, dtype=np.int64)
        self.multi_vms = set(int(j) for j in np.flatnonzero(self.pes > 1))
        self.hist, self.u, self.v = [], np.zeros(self.n), np.zeros(self.m)
        self.s0, self.init, self.over_init, self.locked, self.used_beta = 1.0, False, False, False, False
        self.val_rmse, self.rel_val, self.val_s0_rel = math.inf, 1.0, 1.0
        self.sig_vec, self._diag_u = np.full(self.n, 0.35), None
        le_log = np.log(np.maximum(self.L_est, 1.0))
        self.z = (le_log - float(np.mean(le_log))) / max(float(np.std(le_log)), 1e-6)
        self.u_prior = np.zeros(self.n)
        self.dbg = None

    def _init_prior(self, obs, allow_slope=False):
        sub = obs[::max(1, len(obs) // 48)]
        f0 = [self._eval_grad(np.ones(self.n), np.ones(self.m), o, 15.0, False)[0] for o in sub]
        ys_sub = [o[14] for o in sub]
        self.s0 = float(np.clip(np.median(ys_sub) / max(np.median(f0), 1e-6), 0.12, 4.0))
        self.u_prior = np.full(self.n, math.log(self.s0))

    def add_obs(self, assign, prio, y):
        a = np.asarray(assign, np.int64)
        pr = np.arange(self.n, dtype=float) if prio is None else np.asarray(prio, float)
        order = np.lexsort((self.ids, pr, a)); a_s = a[order]
        ns = np.empty(self.n, bool); ns[0] = True; ns[1:] = a_s[1:] != a_s[:-1]
        starts = np.flatnonzero(ns); ends = np.r_[starts[1:], self.n]
        seg_vm, seg_id = a_s[starts], np.cumsum(ns) - 1
        vspan = {j: (s0, s1) for s0, s1, j in zip(starts.tolist(), ends.tolist(), seg_vm.tolist())}
        msegs = [(s0, s1, j) for j, (s0, s1) in vspan.items() if j in self.multi_vms]
        self.hist.append((order, a_s, starts, ends, seg_vm, seg_id, vspan, msegs, self.inv_mips[a_s],
                          self.rate[a_s], self.inv_pes[a_s], self.pes[a_s] == 1,
                          None if self.dl is None else self.dl[order], self.L_est[order], float(y)))

    def _eval_grad(self, alpha, beta, obs, tau, grad=True, fit_b=False):
        order, a_s, starts, ends, seg_vm, seg_id, vspan, msegs, im_s, rt_s, ip_s, is1, dl_s, Le_s, _ = obs
        et_s = (Le_s * alpha[order]) * im_s * beta[a_s]
        cs = np.cumsum(et_s); fin_s = cs - (cs[starts] - et_s[starts])[seg_id]
        C = np.zeros(self.m); C[seg_vm] = fin_s[ends - 1]
        mpe = {}
        if msegs:
            for s0, s1, j in msegs:
                el = et_s[s0:s1].tolist()
                f0 = f1 = 0.0; p0, p1, fl = [], [], []
                for idx, e in enumerate(el):
                    if f0 <= f1:
                        f0 += e; fl.append(f0)
                        if grad: p0.append(idx)
                    else:
                        f1 += e; fl.append(f1)
                        if grad: p1.append(idx)
                fin_s[s0:s1] = fl
                C[j] = f0 if f0 >= f1 else f1
                if grad: mpe[j] = (s0, s1, f0, f1, p0, p1)
        j_max = int(np.argmax(C)); M = float(C[j_max]); cost = float(np.dot(et_s, rt_s))
        busy_seg = cs[ends - 1] - (cs[starts] - et_s[starts])
        B = np.zeros(self.m); B[seg_vm] = busy_seg * self.inv_pes[seg_vm]
        mB = float(B.mean()); bmax, bmin = int(np.argmax(B)), int(np.argmin(B))
        DI = (B[bmax] - B[bmin]) / mB if mB > 0.0 else 0.0
        F = self.wM * M / self.Mn + self.wC * cost / self.Cn + self.wI * DI
        if self.wR: F += self.wR * float(fin_s.mean()) / self.Mn
        if self.wS and dl_s is not None:
            lat = fin_s - dl_s
            F += self.wS * (float(np.maximum(0.0, lat).mean()) / self.Mn + float((lat > 0.05).mean()))
        wCe = self.wC / self.Cn
        if self.Cmax and cost > self.Cmax: F += self.lam * (cost - self.Cmax) / self.Cmax; wCe += self.lam / self.Cmax
        wMe = self.wM / self.Mn
        if self.D and M > self.D: F += self.lam * (M - self.D) / self.D; wMe += self.lam / self.D
        if not grad: return F, None, None
        ge = wCe * rt_s
        if j_max in mpe:
            s0, s1, f0, f1, p0, p1 = mpe[j_max]
            gl = [0.0] * (s1 - s0)
            for idx in (p0 if f0 >= f1 else p1): gl[idx] = wMe
            ge[s0:s1] += gl
        elif j_max in vspan:
            s0, s1 = vspan[j_max]; ge[s0:s1] += wMe
        if mB > 0.0:
            dB = np.full(self.m, -DI / (self.m * mB)); dB[bmax] += 1.0 / mB; dB[bmin] -= 1.0 / mB
            ge += self.wI * (dB[a_s] * ip_s)
        if (self.wS and dl_s is not None) or self.wR:
            df = np.zeros(self.n)
            if self.wR: df += self.wR / (self.n * self.Mn)
            if self.wS and dl_s is not None:
                sig = 1.0 / (1.0 + np.exp(-np.clip((lat - 0.05) / tau, -20.0, 20.0)))
                df += (self.wS / self.n) * ((lat > 0.0) / self.Mn + (sig * (1.0 - sig)) / tau)
            rcs = np.cumsum(df[::-1])[::-1]; ev = np.zeros(len(ends))
            if len(ends) > 1: ev[:-1] = rcs[ends[:-1]]
            ge[is1] += (rcs - ev[seg_id])[is1]
            for s0, s1, _, _, p0, p1 in mpe.values():
                df_seg = df[s0:s1]
                ge_seg = ge[s0:s1]
                if p0:
                    pa = np.asarray(p0, np.intp)
                    ge_seg[pa] += np.cumsum(df_seg[pa][::-1])[::-1]
                if p1:
                    pb = np.asarray(p1, np.intp)
                    ge_seg[pb] += np.cumsum(df_seg[pb][::-1])[::-1]
        gus = ge * et_s; gu = np.empty(self.n); gu[order] = gus
        if fit_b:
            csg = np.cumsum(gus); gv = np.zeros(self.m)
            gv[seg_vm] = csg[ends - 1] - (csg[starts] - gus[starts])
            return F, gu, gv
        return F, gu, None

    def _rmse(self, u, v, obs_list):
        a, b = np.exp(u), np.exp(v)
        return math.sqrt(sum((o[14] - self._eval_grad(a, b, o, 5.0, False)[0]) ** 2 for o in obs_list) / max(1, len(obs_list)))

    def _lm(self, obs_list, u0, v0, fit_b, iters, stop_t, ym, damp=0.024, toff=0):
        T, n, m = len(obs_list), self.n, self.m
        dim = n + m if fit_b else n
        u, v, J, res = u0.copy(), v0.copy(), np.empty((T, dim)), np.empty(T)
        over = T >= int(1.30 * n)
        ru = (3.0e-5 if over else (6.0e-4 if T >= int(1.05 * n) else 1.4e-3)) * ym * ym
        rv = 1.3e-3 * ym * ym
        sub = obs_list[::max(1, T // 36)]
        ulo, uhi, vlo, vhi = math.log(0.05), math.log(15.0), math.log(0.65), math.log(1.55)
        rmse, prev_rmse, stall, diag_u, diag_v = math.inf, math.inf, 0, None, None
        for it in range(iters):
            if clock() >= stop_t: break
            a, b, tau = np.exp(u), np.exp(v), max(2.2, 16.0 * (0.60 ** (it + toff)))
            for t, o in enumerate(obs_list):
                Fh, gu, gv = self._eval_grad(a, b, o, tau, True, fit_b)
                J[t, :n] = gu
                if fit_b: J[t, n:] = gv
                res[t] = o[14] - Fh
            rmse = float(np.sqrt(np.mean(res * res)))
            if rmse < 0.0004 * ym:
                diag_u = np.sum(J[:, :n] ** 2, axis=0)
                if fit_b: diag_v = np.sum(J[:, n:] ** 2, axis=0)
                break
            if it >= 3 and prev_rmse < math.inf and (prev_rmse - rmse) < 0.003 * prev_rmse:
                stall += 1
                if stall >= 2:
                    diag_u = np.sum(J[:, :n] ** 2, axis=0)
                    if fit_b: diag_v = np.sum(J[:, n:] ** 2, axis=0)
                    break
            else:
                stall = 0
            prev_rmse = rmse
            pd = np.full(dim, ru); td = np.empty(dim)
            td[:n] = (u - float(np.median(u))) if over else (u - self.u_prior)
            if fit_b: pd[n:], td[n:] = rv, v
            if T < dim:
                diag = np.sum(J * J, axis=0); diag_u = diag[:n].copy()
                if fit_b: diag_v = diag[n:].copy()
                b_rhs = J.T @ res - pd * td
            else:
                JTJ, JTr = J.T @ J, J.T @ res
                diag = np.diag(JTJ).copy(); diag_u = diag[:n].copy()
                if fit_b: diag_v = diag[n:].copy()
                rhs = JTr - pd * td
            sr0 = self._rmse(u, v, sub)
            accepted = False
            for _retry in range(3):
                if clock() >= stop_t: break
                try:
                    if T < dim:
                        inv_d = 1.0 / (damp * diag + pd)
                        bd = b_rhs * inv_d; Jd = J * inv_d
                        z = np.linalg.solve(np.eye(T) + Jd @ J.T, Jd @ b_rhs)
                        step = bd - Jd.T @ z
                    else:
                        step = np.linalg.solve(JTJ + np.diag(damp * diag + pd), rhs)
                except np.linalg.LinAlgError:
                    damp = min(8.0, damp * 4.0); continue
                step[:n] = np.clip(step[:n], -1.2, 1.2)
                if fit_b: step[n:] = np.clip(step[n:], -0.35, 0.35)
                blr, bsr, bu, bv = 0.0, sr0, u, v
                for lr in (1.0, 0.55, 0.25):
                    ut = np.clip(u + lr * step[:n], ulo, uhi)
                    if fit_b:
                        vt = np.clip(v + lr * step[n:], vlo, vhi)
                        vm = float(np.mean(vt)); vt -= vm; ut = np.clip(ut + vm, ulo, uhi)
                    else: vt = v
                    sr = self._rmse(ut, vt, sub)
                    if sr < bsr:
                        bsr, blr, bu, bv = sr, lr, ut, vt
                        if lr == 1.0 and sr < sr0 * 0.88: break
                if blr > 0.0:
                    u, v, accepted = bu, bv, True
                    if blr >= 0.5: damp = max(1e-4, damp * 0.58)
                    break
                damp = min(8.0, damp * 4.0)
                if damp >= 8.0: break
            if not accepted and damp >= 8.0: break
        if fit_b and diag_v is not None:
            med_dv = float(np.median(diag_v))
            if med_dv > 1e-12:
                thr_dv = 0.02 * med_dv
                weak = diag_v < thr_dv
                if np.any(weak):
                    v = np.where(weak, v * (diag_v / thr_dv), v)
                    vm = float(np.mean(v)); v -= vm; u = np.clip(u + vm, ulo, uhi)
        if diag_u is not None: self._diag_u = diag_u
        return u, v, rmse

    def fit(self, stop_t, max_iters=11, max_obs=None, allow_beta=True):
        if len(self.hist) < 20:
            return self.L_est * np.exp(self.u), self.mips_nom / np.exp(self.v)
        obs = self.hist if (max_obs is None or len(self.hist) <= max_obs) else self.hist[-max_obs:]
        ys = np.array([o[14] for o in obs]); ym = max(0.20, float(np.median(ys)))
        is_over = len(obs) >= self.n
        if not self.init:
            self._init_prior(obs, allow_slope=(not is_over))
            self.u[:], self.v[:], self.init = self.u_prior.copy(), 0.0, True
            if is_over: self.over_init = True
        elif is_over and not self.over_init:
            self._init_prior(obs, allow_slope=False)
            self.u[:], self.v[:], self.over_init = self.u_prior.copy(), 0.0, True
        nv = min(28, max(10, len(obs) // 20)); tr_o, va_o = obs[:-nv], obs[-nv:]
        vz = np.zeros(self.m)
        self.val_s0_rel = self._rmse(self.u_prior, vz, va_o) / ym
        if self.locked and allow_beta:
            t_mid = clock() + max(0.2, stop_t - clock()) * 0.72
            u_tr, v_tr, _ = self._lm(tr_o, self.u, self.v, self.used_beta, max(3, max_iters - 2), t_mid, ym, 0.010, 2)
            vr = self._rmse(u_tr, v_tr, va_o)
            if clock() < stop_t - 0.10:
                u_tr, v_tr, _ = self._lm(obs, u_tr, v_tr, self.used_beta, 3, stop_t, ym, 0.006, 6)
            self.u, self.v = u_tr, v_tr
            if math.isfinite(vr):
                self.val_rmse, self.rel_val = vr, vr / ym
        else:
            can_b = allow_beta and len(tr_o) >= int(0.95 * (self.n + self.m))
            si = 4 if can_b else max_iters
            t_sc = clock() + max(0.2, stop_t - clock()) * (0.36 if can_b else 1.0)
            u1, v1, _ = self._lm(tr_o, self.u, vz, False, si, t_sc, ym)
            v1r = self._rmse(u1, v1, va_o); bu, bv, bval, ub = u1, v1, v1r, False
            if can_b and clock() < stop_t - 0.15:
                if v1r <= 0.022 * ym:
                    u1, v1, _ = self._lm(tr_o, u1, vz, False, max(2, max_iters - si), stop_t - 0.10, ym, 0.008, si)
                    bu, bv, bval, ub = u1, v1, self._rmse(u1, v1, va_o), False
                else:
                    u2, v2, _ = self._lm(tr_o, self.u_prior, vz, True, 4, clock() + (stop_t - clock()) * 0.48, ym)
                    v2r = self._rmse(u2, v2, va_o); v2s = float(np.std(v2))
                    self.dbg = (round(v2r / max(v1r, 1e-12), 3), round(v2s, 4), round(v1r / ym, 4))
                    if v2r < v1r * 0.80 and v2s > 0.032:
                        u2, v2, _ = self._lm(tr_o, u2, v2, True, max_iters, stop_t - 0.12, ym, 0.012, 4)
                        bu, bv, bval, ub = u2, v2, self._rmse(u2, v2, va_o), True
                    else:
                        u1, v1, _ = self._lm(tr_o, u1, vz, False, max_iters - 2, stop_t - 0.12, ym, 0.012, si)
                        v1r = self._rmse(u1, v1, va_o)
                        bu, bv, bval, ub = (u2, v2, v2r, True) if (v2r < v1r * 0.78 and v2s > 0.032) else (u1, v1, v1r, False)
            if allow_beta and len(obs) >= int(1.05 * (self.n + self.m)):
                if ub or bval <= 0.018 * ym: self.locked = True
                if clock() < stop_t - 0.10: bu, bv, _ = self._lm(obs, bu, bv, ub, 3, stop_t, ym, 0.006, 6)
            self.u, self.v, self.val_rmse, self.rel_val, self.used_beta = bu, bv, bval, bval / ym, ub
        if self._diag_u is not None:
            sy = max(self.val_rmse, 0.0006 * ym)
            rs = np.clip(1.35 / np.sqrt(np.maximum(self._diag_u, 0.0) / (sy * sy) + 1.0 / 0.1225), 0.012, 0.32)
            if is_over and self.rel_val < 0.012:
                rs = np.minimum(rs, 0.09)
            self.sig_vec = rs
        return self.L_est * np.exp(self.u), self.mips_nom / np.exp(self.v)


def _extrema(stats, m):
    """Fast O(m) top-3 makespan and top-3/bottom-3 load tracker (no sorting allocations)."""
    m1 = m2 = m3 = -1.0; mi1 = mi2 = -1
    h1 = h2 = h3 = -1.0; hi1 = hi2 = -1
    l1 = l2 = l3 = 1e300; li1 = li2 = -1
    for j in range(m):
        s = stats[j]; mk, ld = s[0], s[2]
        if mk > m1: m3, m2, mi2, m1, mi1 = m2, m1, mi1, mk, j
        elif mk > m2: m3, m2, mi2 = m2, mk, j
        elif mk > m3: m3 = mk
        if ld > h1: h3, h2, hi2, h1, hi1 = h2, h1, hi1, ld, j
        elif ld > h2: h3, h2, hi2 = h2, ld, j
        elif ld > h3: h3 = ld
        if ld < l1: l3, l2, li2, l1, li1 = l2, l1, li1, ld, j
        elif ld < l2: l3, l2, li2 = l2, ld, j
        elif ld < l3: l3 = ld
    return ((m1, mi1), (m2, mi2), m3, (l1, li1), (l2, li2), l3, (h1, hi1), (h2, hi2), h3)


def hybrid_search(mdl: Surrogate, stop_t: float, rng, init_qs=None, t0_fac=0.005, do_vnd=True):
    """O(1) 3-phase SA + Atomic LNS Ruin-and-Recreate + Full Deterministic VND."""
    t0 = clock(); dur = max(0.04, stop_t - t0)
    n, m, dl, L = mdl.n, mdl.m, mdl.dl, mdl.L
    inv_m, bisect_l = 1.0 / m, bisect.bisect_left
    elig, esets, tiers, t_tier = mdl.eligible, mdl.elig_sets, mdl.tiers, mdl.t_tier
    exp_c, cheap_c, fast_c = mdl.exp_c, mdl.cheap_c, mdl.fast_c

    qs = construct_mct(mdl) if init_qs is None else [list(q) for q in init_qs]
    stats = [mdl.vm_stats(j, qs[j]) for j in range(m)]
    sc, sl, stard, slate, sresp = (sum(s[k] for s in stats) for k in (1, 2, 3, 4, 5))
    smk2 = sum(s[0] * s[0] for s in stats)
    l2_scale = mdl.wM * inv_m / max(mdl.Mn, 1.0)
    w_l2 = 0.0

    def eval_f(M, cost, mx, mn, sum_l, td, lt, rp):
        di = (mx - mn) / (sum_l * inv_m) if sum_l > 0.0 else 0.0
        f = mdl.wM * M + mdl.wC * cost + mdl.wI * di + mdl.wSt * td + mdl.wSl * lt
        if mdl.wR: f += mdl.wR * rp
        if mdl.D and M > mdl.D: f += mdl.lam * (M - mdl.D) / mdl.D
        if mdl.Cmax and cost > mdl.Cmax: f += mdl.lam * (cost - mdl.Cmax) / mdl.Cmax
        return f

    def base_ex(tp, j, k=-1):
        bm = tp[0][0] if (tp[0][1] != j and tp[0][1] != k) else (tp[1][0] if (tp[1][1] != j and tp[1][1] != k) else tp[2])
        bh = tp[6][0] if (tp[6][1] != j and tp[6][1] != k) else (tp[7][0] if (tp[7][1] != j and tp[7][1] != k) else tp[8])
        bl = tp[3][0] if (tp[3][1] != j and tp[3][1] != k) else (tp[4][0] if (tp[4][1] != j and tp[4][1] != k) else tp[5])
        return bm, bh, bl

    def try2(j, sj, k, sk):
        oj, ok = stats[j], stats[k]
        mj, mk, lj, lk = sj[0], sk[0], sj[2], sk[2]
        bm = top[0][0] if (top[0][1] != j and top[0][1] != k) else (top[1][0] if (top[1][1] != j and top[1][1] != k) else top[2])
        M = mj if mj > mk else mk; M = bm if bm > M else M
        bh = top[6][0] if (top[6][1] != j and top[6][1] != k) else (top[7][0] if (top[7][1] != j and top[7][1] != k) else top[8])
        mx = lj if lj > lk else lk; mx = bh if bh > mx else mx
        bl = top[3][0] if (top[3][1] != j and top[3][1] != k) else (top[4][0] if (top[4][1] != j and top[4][1] != k) else top[5])
        mn = lj if lj < lk else lk; mn = bl if bl < mn else mn
        return eval_f(M, sc - oj[1] - ok[1] + sj[1] + sk[1], mx, mn, sl - oj[2] - ok[2] + lj + lk,
                      stard - oj[3] - ok[3] + sj[3] + sk[3], slate - oj[4] - ok[4] + sj[4] + sk[4],
                      sresp - oj[5] - ok[5] + sj[5] + sk[5])

    def apply2(j, qj, sj, k, qk, sk, nf):
        nonlocal sc, sl, stard, slate, sresp, smk2, top, cur_f, best_f, best_qs
        oj, ok = stats[j], stats[k]; qs[j], qs[k], stats[j], stats[k] = qj, qk, sj, sk
        sc += sj[1] + sk[1] - oj[1] - ok[1]; sl += sj[2] + sk[2] - oj[2] - ok[2]
        stard += sj[3] + sk[3] - oj[3] - ok[3]; slate += sj[4] + sk[4] - oj[4] - ok[4]; sresp += sj[5] + sk[5] - oj[5] - ok[5]
        smk2 += sj[0] * sj[0] + sk[0] * sk[0] - oj[0] * oj[0] - ok[0] * ok[0]
        top, cur_f = _extrema(stats, m), nf
        if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]

    def scdf(cdf):
        p = bisect_l(cdf, rng.random() * cdf[-1])
        return p if p < len(cdf) else len(cdf) - 1

    top = _extrema(stats, m)
    cur_f = eval_f(top[0][0], sc, top[6][0], top[3][0], sl, stard, slate, sresp)
    best_qs, best_f = [list(q) for q in qs], cur_f
    f_ref = max(0.20, cur_f)
    T0 = max(0.0008, min(0.012, t0_fac * f_ref))
    T1 = max(2e-6, 1.0e-5 * f_ref)
    log_r = math.log(T1 / T0)
    sa_end = t0 + dur * (0.84 if do_vnd else 1.0)
    sa_dur = max(0.02, sa_end - t0)
    steps, reverted = 0, False

    while clock() < sa_end:
        prog = (clock() - t0) / sa_dur
        if prog < 0.78:
            T = T0 * math.exp(log_r * (prog / 0.78))
            w_l2 = 0.14 * max(0.0, 1.0 - prog / 0.72) * l2_scale
        elif prog < 0.90:
            T = (T0 * 0.14) * math.exp(math.log(T1 / (T0 * 0.14)) * ((prog - 0.78) / 0.12))
            w_l2 = 0.0
        else:
            T = 0.0
            w_l2 = 0.0
            if not reverted and cur_f > best_f:
                reverted = True
                qs = [list(q) for q in best_qs]; stats = [mdl.vm_stats(j, qs[j]) for j in range(m)]
                sc, sl, stard, slate, sresp = (sum(s[k] for s in stats) for k in (1, 2, 3, 4, 5))
                smk2 = sum(s[0] * s[0] for s in stats)
                top, cur_f = _extrema(stats, m), best_f

        late_c = mdl.find_late(qs, stats)

        # Periodic Atomic LNS Ruin-and-Recreate (3-6 correlated tasks)
        rem_list, saved = [], {}
        for _ in range(rng.randint(3, 6)):
            j = rng.choice(late_c)[0] if (late_c and rng.random() < 0.55) else (top[0][1] if rng.random() < 0.5 else scdf(exp_c))
            if not qs[j]: continue
            if j not in saved: saved[j] = (list(qs[j]), stats[j])
            rem_list.append(qs[j].pop(rng.randrange(len(qs[j]))))
        if rem_list:
            t_sc, t_sl, t_td, t_lt, t_rp = sc, sl, stard, slate, sresp
            for j, (_, os) in saved.items():
                ns = mdl.vm_stats(j, qs[j]); stats[j] = ns
                t_sc += ns[1] - os[1]; t_sl += ns[2] - os[2]; t_td += ns[3] - os[3]; t_lt += ns[4] - os[4]; t_rp += ns[5] - os[5]
            rem_list.sort(key=lambda i: (dl[i] if dl else 0.0, -L[i]))
            tt = _extrema(stats, m)
            for i in rem_list:
                el = elig[i]
                cv = el if len(el) <= 12 else (({tt[3][1], tt[4][1]} | {scdf(cheap_c) for _ in range(4)} | {scdf(fast_c) for _ in range(4)}) & esets[i])
                if not cv: cv = el[:10]
                bj, bf, bq, bs = -1, 1e300, None, None
                for v in cv:
                    qv = insert_edd(qs[v], i, dl); sv = mdl.vm_stats(v, qv); ov = stats[v]
                    bm, bh, bl = base_ex(tt, v)
                    nf = eval_f(max(sv[0], bm), t_sc - ov[1] + sv[1], max(sv[2], bh), min(sv[2], bl), t_sl - ov[2] + sv[2],
                                t_td - ov[3] + sv[3], t_lt - ov[4] + sv[4], t_rp - ov[5] + sv[5])
                    if nf < bf: bf, bj, bq, bs = nf, v, qv, sv
                if bj not in saved: saved[bj] = (list(qs[bj]), stats[bj])
                ov = stats[bj]; bq, bs = mdl.order_vm(bj, bq); qs[bj], stats[bj] = bq, bs
                t_sc += bs[1] - ov[1]; t_sl += bs[2] - ov[2]; t_td += bs[3] - ov[3]; t_lt += bs[4] - ov[4]; t_rp += bs[5] - ov[5]
                tt = _extrema(stats, m)
            nf = eval_f(tt[0][0], t_sc, tt[6][0], tt[3][0], t_sl, t_td, t_lt, t_rp)
            df = nf - cur_f
            if df <= 0.0 or (T > 0.0 and df < 18.0 * T and rng.random() < math.exp(-df / T)):
                sc, sl, stard, slate, sresp, top, cur_f = t_sc, t_sl, t_td, t_lt, t_rp, tt, nf
                smk2 = sum(s[0] * s[0] for s in stats)
                if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]
            else:
                for j, (oq, os) in saved.items(): qs[j], stats[j] = oq, os

        # Fast O(1) SA Inner Loop (320 steps) with annealed L2 makespan plateau breaker
        inv_T = (1.0 / T) if T > 0.0 else 0.0
        for _ in range(320):
            steps += 1; r = rng.random()
            if late_c and r < 0.32:
                j, idx, i = rng.choice(late_c)
                if idx >= len(qs[j]) or qs[j][idx] != i: continue
                el, _, fc = tiers[t_tier[i]]
                if len(el) <= 1: continue
                k = el[scdf(fc)]
                if k == j: continue
                if rng.random() < 0.45 or not qs[k]:
                    qj, sj = mdl.order_vm(j, qs[j][:idx] + qs[j][idx + 1:])
                    qk, sk = mdl.order_vm(k, insert_edd(qs[k], i, dl))
                else:
                    qkc = qs[k]; Li = L[i]
                    y = min((rng.randrange(len(qkc)) for _ in range(4)), key=lambda yy: abs(L[qkc[yy]] - Li))
                    i2 = qkc[y]
                    if j not in esets[i2]: continue
                    qj, sj = mdl.order_vm(j, insert_edd(qs[j][:idx] + qs[j][idx + 1:], i2, dl))
                    qk, sk = mdl.order_vm(k, insert_edd(qkc[:y] + qkc[y + 1:], i, dl))
                nf = try2(j, sj, k, sk)
                df = (nf - cur_f) + (w_l2 * (sj[0] * sj[0] + sk[0] * sk[0] - stats[j][0] * stats[j][0] - stats[k][0] * stats[k][0]) if w_l2 > 0.0 else 0.0)
                if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
                    apply2(j, qj, sj, k, qk, sk, nf)
            elif r < 0.64:
                rr = rng.random()
                j = top[0][1] if rr < 0.42 else (scdf(exp_c) if rr < 0.72 else rng.randrange(m))
                if not qs[j]: continue
                idx = rng.randrange(len(qs[j])); i = qs[j][idx]
                el, cc, _ = tiers[t_tier[i]]
                if len(el) <= 1: continue
                rr2 = rng.random()
                if rr2 < 0.42: k = el[scdf(cc)]
                elif rr2 < 0.78: k = (top[3][1] if top[3][1] != j else top[4][1]) if len(el) == m else min(el, key=lambda v: stats[v][2] if v != j else 1e300)
                else: k = rng.choice(el)
                if k == j or k < 0: continue
                qj, qk = qs[j][:idx] + qs[j][idx + 1:], insert_edd(qs[k], i, dl)
                need_mh = ((steps & 7) == 0)
                qj, sj = mdl.order_vm(j, qj) if need_mh else (qj, mdl.vm_stats(j, qj))
                qk, sk = mdl.order_vm(k, qk) if need_mh else (qk, mdl.vm_stats(k, qk))
                nf = try2(j, sj, k, sk)
                df = (nf - cur_f) + (w_l2 * (sj[0] * sj[0] + sk[0] * sk[0] - stats[j][0] * stats[j][0] - stats[k][0] * stats[k][0]) if w_l2 > 0.0 else 0.0)
                if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
                    apply2(j, qj, sj, k, qk, sk, nf)
            elif r < 0.94:
                rs = rng.random()
                if rs < 0.35:
                    j, k = scdf(exp_c), scdf(cheap_c)
                elif rs < 0.70:
                    j = top[0][1] if rng.random() < 0.65 else top[1][1]
                    k = top[3][1] if (top[3][1] != j and rng.random() < 0.55) else (top[4][1] if (top[4][1] != j and rng.random() < 0.5) else rng.randrange(m))
                else:
                    j, k = rng.randrange(m), rng.randrange(m)
                if j < 0 or k < 0 or j == k or not qs[j] or not qs[k]: continue
                x, y = rng.randrange(len(qs[j])), rng.randrange(len(qs[k]))
                i1, i2 = qs[j][x], qs[k][y]
                if k not in esets[i1] or j not in esets[i2]: continue
                qj, qk = insert_edd(qs[j][:x] + qs[j][x + 1:], i2, dl), insert_edd(qs[k][:y] + qs[k][y + 1:], i1, dl)
                need_mh = ((steps & 7) == 0)
                qj, sj = mdl.order_vm(j, qj) if need_mh else (qj, mdl.vm_stats(j, qj))
                qk, sk = mdl.order_vm(k, qk) if need_mh else (qk, mdl.vm_stats(k, qk))
                nf = try2(j, sj, k, sk)
                df = (nf - cur_f) + (w_l2 * (sj[0] * sj[0] + sk[0] * sk[0] - stats[j][0] * stats[j][0] - stats[k][0] * stats[k][0]) if w_l2 > 0.0 else 0.0)
                if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
                    apply2(j, qj, sj, k, qk, sk, nf)
            else:
                j = top[0][1] if (rng.random() < 0.35 and top[0][1] >= 0) else rng.randrange(m)
                qj = qs[j]
                if len(qj) < 2: continue
                x, y = rng.randrange(len(qj)), rng.randrange(len(qj))
                if x == y: continue
                qn = list(qj)
                if rng.random() < 0.5: qn.insert(y, qn.pop(x))
                else: qn[x], qn[y] = qn[y], qn[x]
                sn, oj = mdl.vm_stats(j, qn), stats[j]; bm, bh, bl = base_ex(top, j)
                nf = eval_f(max(sn[0], bm), sc - oj[1] + sn[1], max(sn[2], bh), min(sn[2], bl), sl - oj[2] + sn[2],
                            stard - oj[3] + sn[3], slate - oj[4] + sn[4], sresp - oj[5] + sn[5])
                df = (nf - cur_f) + (w_l2 * (sn[0] * sn[0] - oj[0] * oj[0]) if w_l2 > 0.0 else 0.0)
                if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
                    qs[j], stats[j] = qn, sn
                    sc += sn[1] - oj[1]; sl += sn[2] - oj[2]; stard += sn[3] - oj[3]; slate += sn[4] - oj[4]; sresp += sn[5] - oj[5]
                    smk2 += sn[0] * sn[0] - oj[0] * oj[0]
                    top, cur_f = _extrema(stats, m), nf
                    if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]

    if not do_vnd:
        return best_qs, best_f

    # Full Deterministic VND Polish on best_qs
    qs = [list(q) for q in best_qs]
    stats = [mdl.vm_stats(j, qs[j]) for j in range(m)]
    sc, sl, stard, slate, sresp = (sum(s[k] for s in stats) for k in (1, 2, 3, 4, 5))
    top = _extrema(stats, m)
    cur_f = eval_f(top[0][0], sc, top[6][0], top[3][0], sl, stard, slate, sresp)
    vnd_end = max(stop_t, clock() + 0.08)

    for _ in range(3):
        if clock() >= vnd_end: break
        improved = False
        # 1. Moore-Hodgson sweep on all VMs
        if dl is not None:
            for j in range(m):
                if stats[j][4] <= 0.005: continue
                qm, sm = mdl.order_vm(j, qs[j])
                if qm != qs[j]:
                    oj = stats[j]; bm, bh, bl = base_ex(top, j)
                    nf = eval_f(max(sm[0], bm), sc - oj[1] + sm[1], max(sm[2], bh), min(sm[2], bl), sl - oj[2] + sm[2],
                                stard - oj[3] + sm[3], slate - oj[4] + sm[4], sresp - oj[5] + sm[5])
                    if nf < cur_f - 1e-10:
                        qs[j], stats[j] = qm, sm
                        sc += sm[1] - oj[1]; sl += sm[2] - oj[2]; stard += sm[3] - oj[3]; slate += sm[4] - oj[4]; sresp += sm[5] - oj[5]
                        top, cur_f, improved = _extrema(stats, m), nf, True

        # 2. Late-task exhaustive relocate + size-matched swap
        if dl is not None and clock() < vnd_end:
            for j, _, i in mdl.find_late(qs, stats):
                if clock() >= vnd_end or i not in qs[j]: continue
                idx = qs[j].index(i); qj_rem = qs[j][:idx] + qs[j][idx + 1:]
                qj_r, sj_r = mdl.order_vm(j, qj_rem)
                bf, bmv = cur_f - 1e-10, None
                Li = L[i]
                for k in elig[i]:
                    if k == j: continue
                    qk_n, sk_n = mdl.order_vm(k, insert_edd(qs[k], i, dl))
                    nf = try2(j, sj_r, k, sk_n)
                    if nf < bf: bf, bmv = nf, (qj_r, sj_r, k, qk_n, sk_n)
                    # Top-4 size-matched swaps on VM k
                    qkc = qs[k]
                    if qkc:
                        ys = sorted(range(len(qkc)), key=lambda y: abs(L[qkc[y]] - Li))[:4]
                        for y in ys:
                            i2 = qkc[y]
                            if j not in esets[i2]: continue
                            qj_s, sj_s = mdl.order_vm(j, insert_edd(qj_rem, i2, dl))
                            qk_s, sk_s = mdl.order_vm(k, insert_edd(qkc[:y] + qkc[y + 1:], i, dl))
                            nf = try2(j, sj_s, k, sk_s)
                            if nf < bf: bf, bmv = nf, (qj_s, sj_s, k, qk_s, sk_s)
                if bmv is not None:
                    apply2(j, bmv[0], bmv[1], bmv[2], bmv[3], bmv[4], bf)
                    improved = True

        # 3. Bottleneck makespan relocate + size-smaller swap (VMs within 98% of M)
        if clock() < vnd_end:
            mk_cut = top[0][0] * 0.98
            b_vms = [j for j in range(m) if stats[j][0] >= mk_cut]
            for j in b_vms[:4]:
                if clock() >= vnd_end: break
                for i in list(qs[j]):
                    if clock() >= vnd_end or i not in qs[j]: continue
                    idx = qs[j].index(i); qj_rem = qs[j][:idx] + qs[j][idx + 1:]
                    qj_r, sj_r = mdl.order_vm(j, qj_rem) if stats[j][4] > 0.01 else (qj_rem, mdl.vm_stats(j, qj_rem))
                    bf, bmv = cur_f - 1e-10, None
                    Li = L[i]
                    cand_k = sorted((v for v in elig[i] if v != j), key=lambda v: stats[v][0])[:10]
                    for ci, k in enumerate(cand_k):
                        qk_n = insert_edd(qs[k], i, dl)
                        qk_n, sk_n = mdl.order_vm(k, qk_n) if (stats[k][4] > 0.01 or dl is not None) else (qk_n, mdl.vm_stats(k, qk_n))
                        nf = try2(j, sj_r, k, sk_n)
                        if nf < bf: bf, bmv = nf, (qj_r, sj_r, k, qk_n, sk_n)
                        if ci < 4 and qs[k]:
                            qkc = qs[k]
                            ys = [y for y in range(len(qkc)) if L[qkc[y]] < Li * 0.85 and j in esets[qkc[y]]]
                            if len(ys) > 3:
                                ys.sort(key=lambda y: -L[qkc[y]])
                                ys = ys[:3]
                            for y in ys:
                                i2 = qkc[y]
                                qj_s = insert_edd(qj_rem, i2, dl)
                                qk_s = insert_edd(qkc[:y] + qkc[y + 1:], i, dl)
                                qj_s, sj_s = mdl.order_vm(j, qj_s) if dl is not None else (qj_s, mdl.vm_stats(j, qj_s))
                                qk_s, sk_s = mdl.order_vm(k, qk_s) if dl is not None else (qk_s, mdl.vm_stats(k, qk_s))
                                nf = try2(j, sj_s, k, sk_s)
                                if nf < bf: bf, bmv = nf, (qj_s, sj_s, k, qk_s, sk_s)
                    if bmv is not None:
                        apply2(j, bmv[0], bmv[1], bmv[2], bmv[3], bmv[4], bf)
                        improved = True

        # 4. Expensive-VM cost relocate + cost-saving swap (top-3 cost_rate VMs -> cheapest eligible)
        if clock() < vnd_end:
            exp_vms = sorted(range(m), key=lambda v: mdl.cost_rate[v], reverse=True)[:3]
            for j in exp_vms:
                if clock() >= vnd_end: break
                for i in list(qs[j]):
                    if clock() >= vnd_end or i not in qs[j]: continue
                    idx = qs[j].index(i); qj_rem = qs[j][:idx] + qs[j][idx + 1:]
                    qj_r, sj_r = mdl.order_vm(j, qj_rem) if stats[j][4] > 0.01 else (qj_rem, mdl.vm_stats(j, qj_rem))
                    bf, bmv = cur_f - 1e-10, None
                    Li = L[i]
                    cand_k = sorted((v for v in elig[i] if v != j and mdl.cost_rate[v] < mdl.cost_rate[j]),
                                    key=lambda v: (mdl.cost_rate[v], stats[v][0]))[:8]
                    for ci, k in enumerate(cand_k):
                        qk_n = insert_edd(qs[k], i, dl)
                        qk_n, sk_n = mdl.order_vm(k, qk_n) if dl is not None else (qk_n, mdl.vm_stats(k, qk_n))
                        nf = try2(j, sj_r, k, sk_n)
                        if nf < bf: bf, bmv = nf, (qj_r, sj_r, k, qk_n, sk_n)
                        if ci < 4 and qs[k]:
                            qkc = qs[k]
                            ys = [y for y in range(len(qkc)) if L[qkc[y]] < Li * 0.78 and j in esets[qkc[y]]]
                            if len(ys) > 3:
                                ys.sort(key=lambda y: L[qkc[y]])
                                ys = ys[:3]
                            for y in ys:
                                i2 = qkc[y]
                                qj_s = insert_edd(qj_rem, i2, dl)
                                qk_s = insert_edd(qkc[:y] + qkc[y + 1:], i, dl)
                                qj_s, sj_s = mdl.order_vm(j, qj_s) if dl is not None else (qj_s, mdl.vm_stats(j, qj_s))
                                qk_s, sk_s = mdl.order_vm(k, qk_s) if dl is not None else (qk_s, mdl.vm_stats(k, qk_s))
                                nf = try2(j, sj_s, k, sk_s)
                                if nf < bf: bf, bmv = nf, (qj_s, sj_s, k, qk_s, sk_s)
                    if bmv is not None:
                        apply2(j, bmv[0], bmv[1], bmv[2], bmv[3], bmv[4], bf)
                        improved = True

        if not improved: break

    return [list(q) for q in qs], cur_f


def oracle_polish(p, mdl, best_qs, best_f, evaluate, rng, stop_t, max_fe=None, sla_focus=False, sla_sig=None):
    """Surrogate-Screened True-Oracle Batch Polish with Disjoint Move Merging & O(1) Compliance."""
    n, m, dl, L, elig, esets = p.n, p.m, mdl.dl, mdl.L, mdl.eligible, mdl.elig_sets
    inv_m = 1.0 / m
    sig_p = (1.0 if sla_sig is None else float(sla_sig)) if sla_focus else 0.0
    mdl.set_mode(sig_p, 1.0)
    cur_st = [mdl.vm_stats(j, best_qs[j]) for j in range(m)]
    sc, sl, stard, slate, sresp = (sum(s[k] for s in cur_st) for k in (1, 2, 3, 4, 5))
    top = _extrema(cur_st, m)
    mmk, mcr = top[0][0] + 1e-9, max(mdl.cost_rate) + 1e-9
    v_out = [1.0 + 3.0 * (cur_st[j][0] / mmk) + 1.5 * (mdl.cost_rate[j] / mcr) + 4.0 * cur_st[j][4] for j in range(m)]
    v_in = [1.0 + 3.0 * (1.0 - cur_st[j][0] / mmk) + 2.0 * (1.0 - mdl.cost_rate[j] / mcr) for j in range(m)]
    fw, lp, fe0 = [x * x for x in mdl.mips], (0.45 if sla_focus else 0.24), evaluate.used
    cur_sla = (stard / n / mdl.Mn + slate / n) if (sla_focus and dl is not None) else 0.0

    def cur_f_eval():
        di = (top[6][0] - top[3][0]) / (sl * inv_m) if sl > 0.0 else 0.0
        f = mdl.wM * top[0][0] + mdl.wC * sc + mdl.wI * di + mdl.wSt * stard + mdl.wSl * slate
        if mdl.wR: f += mdl.wR * sresp
        if mdl.D and top[0][0] > mdl.D: f += mdl.lam * (top[0][0] - mdl.D) / mdl.D
        if mdl.Cmax and sc > mdl.Cmax: f += mdl.lam * (sc - mdl.Cmax) / mdl.Cmax
        return f

    cur_sf = cur_f_eval()

    def resync():
        nonlocal cur_st, sc, sl, stard, slate, sresp, top, cur_sla, cur_sf
        mdl.set_mode(sig_p, 1.0)
        cur_st = [mdl.vm_stats(j, best_qs[j]) for j in range(m)]
        sc, sl, stard, slate, sresp = (sum(s[k] for s in cur_st) for k in (1, 2, 3, 4, 5))
        top = _extrema(cur_st, m)
        cur_sla = (stard / n / mdl.Mn + slate / n) if (sla_focus and dl is not None) else 0.0
        cur_sf = cur_f_eval()

    def surr_score(ch):
        c_ = sc; l_ = sl; td_ = stard; lt_ = slate; rp_ = sresp
        vms = tuple(ch.keys())
        j = vms[0]; k = vms[1] if len(vms) > 1 else -1
        bm = top[0][0] if (top[0][1] != j and top[0][1] != k) else (top[1][0] if (top[1][1] != j and top[1][1] != k) else top[2])
        bh = top[6][0] if (top[6][1] != j and top[6][1] != k) else (top[7][0] if (top[7][1] != j and top[7][1] != k) else top[8])
        bl = top[3][0] if (top[3][1] != j and top[3][1] != k) else (top[4][0] if (top[4][1] != j and top[4][1] != k) else top[5])
        M = bm; mx = bh; mn = bl
        for v, qv in ch.items():
            ns = mdl.vm_stats(v, qv); os = cur_st[v]
            if ns[0] > M: M = ns[0]
            if ns[2] > mx: mx = ns[2]
            if ns[2] < mn: mn = ns[2]
            c_ += ns[1] - os[1]; l_ += ns[2] - os[2]; td_ += ns[3] - os[3]; lt_ += ns[4] - os[4]; rp_ += ns[5] - os[5]
        di = (mx - mn) / (l_ * inv_m) if l_ > 0.0 else 0.0
        f = mdl.wM * M + mdl.wC * c_ + mdl.wI * di + mdl.wSt * td_ + mdl.wSl * lt_
        if mdl.wR: f += mdl.wR * rp_
        if mdl.D and M > mdl.D: f += mdl.lam * (M - mdl.D) / mdl.D
        if mdl.Cmax and c_ > mdl.Cmax: f += mdl.lam * (c_ - mdl.Cmax) / mdl.Cmax
        nsla = (td_ / n / mdl.Mn + lt_ / n) if dl is not None else 0.0
        return (f + 0.30 * nsla) if sla_focus else f, nsla, f

    while evaluate.remaining > 0 and clock() < stop_t:
        rem = evaluate.remaining if max_fe is None else min(evaluate.remaining, max_fe - (evaluate.used - fe0))
        bsz = min(rem, 48 if rem > 256 else (24 if rem > 48 else rem))
        if bsz <= 0: break
        late = mdl.find_late(best_qs, cur_st)
        pool_sz = bsz * 2 if (clock() < stop_t - 0.15 and m <= 64) else bsz
        pool, seen, att = [], set(), 0
        while len(pool) < pool_sz and att < pool_sz * 5:
            att += 1; r = rng.random()
            if (late and r < lp) or r < 0.56:
                is_late = bool(late and r < lp)
                if is_late:
                    j, x, i = rng.choice(late); ws = fw
                    if x >= len(best_qs[j]) or best_qs[j][x] != i: continue
                else:
                    j = rng.choices(range(m), weights=v_out)[0]; ws = v_in
                    if not best_qs[j]: continue
                    x = rng.randrange(len(best_qs[j])); i = best_qs[j][x]
                if len(elig[i]) <= 1: continue
                ws_e = [ws[v] if v != j else 0.0 for v in elig[i]]
                if sum(ws_e) <= 0.0: continue
                k = rng.choices(elig[i], weights=ws_e)[0]
                mk = ('r', i, j, k)
                if k == j or mk in seen: continue
                seen.add(mk)
                qj = best_qs[j][:x] + best_qs[j][x + 1:]
                qk = insert_edd(best_qs[k], i, dl)
                if is_late: qj, qk = mdl.order_vm(j, qj)[0], mdl.order_vm(k, qk)[0]
                ch = {j: qj, k: qk}
                sc_v, ns_v, sf_v = surr_score(ch)
                pool.append((sc_v, ns_v, sf_v, (mk, (j, k), ch)))
            elif r < 0.90:
                j = rng.choices(range(m), weights=v_out)[0]
                if not best_qs[j]: continue
                x = rng.randrange(len(best_qs[j])); i1 = best_qs[j][x]
                ws_e = [v_in[v] if (v != j and best_qs[v]) else 0.0 for v in elig[i1]]
                if sum(ws_e) <= 0.0: continue
                k = rng.choices(elig[i1], weights=ws_e)[0]
                if k == j or not best_qs[k]: continue
                qkc = best_qs[k]
                if rng.random() < 0.60 and len(qkc) > 1:
                    Li1 = L[i1]
                    y = min((rng.randrange(len(qkc)) for _ in range(4)), key=lambda yy: abs(L[qkc[yy]] - Li1))
                else:
                    y = rng.randrange(len(qkc))
                i2 = qkc[y]
                mk = ('s', min(i1, i2), max(i1, i2))
                if j not in esets[i2] or mk in seen: continue
                seen.add(mk)
                qj = insert_edd(best_qs[j][:x] + best_qs[j][x + 1:], i2, dl)
                qk = insert_edd(qkc[:y] + qkc[y + 1:], i1, dl)
                ch = {j: qj, k: qk}
                sc_v, ns_v, sf_v = surr_score(ch)
                pool.append((sc_v, ns_v, sf_v, (mk, (j, k), ch)))
            else:
                j = rng.choices(range(m), weights=v_out)[0]; qj = best_qs[j]
                if len(qj) < 2: continue
                x, y = rng.randrange(len(qj)), rng.randrange(len(qj))
                mk = ('o', j, x, y)
                if x == y or mk in seen: continue
                seen.add(mk); qa = list(qj); qa.insert(y, qa.pop(x))
                ch = {j: qa}
                sc_v, ns_v, sf_v = surr_score(ch)
                pool.append((sc_v, ns_v, sf_v, (mk, (j,), ch)))
        if not pool: break
        pool.sort(key=lambda x: x[0])
        n_top = max(1, int(bsz * 0.80))
        chosen = pool[:n_top]
        if len(pool) > n_top and len(chosen) < bsz:
            chosen.extend(rng.sample(pool[n_top:], min(bsz - len(chosen), len(pool) - n_top)))
        moves = [(mv, ns_v, sf_v) for _, ns_v, sf_v, mv in chosen]
        sols = [queues_to_sol([mv[2].get(v, best_qs[v]) for v in range(m)], n) for mv, _, _ in moves]
        imp = []
        for (mv, ns, sf_v), res in zip(moves, evaluate(sols)):
            if not res.feasible or res.fitness is None: continue
            df, vms = best_f - res.fitness, mv[1]
            if sla_focus:
                if (df > 0.0 and ns <= cur_sla * 1.02 + 0.0012) or (df == 0.0 and ns < cur_sla - 0.0003 and sf_v <= cur_sf + 0.0004):
                    imp.append((df + 0.30 * (cur_sla - ns), mv, res.fitness, ns))
            elif df > 0.0:
                imp.append((df, mv, res.fitness, ns))
                v_out[vms[0]] = min(50.0, v_out[vms[0]] * 1.45 + 1.0)
                if len(vms) == 2: v_in[vms[1]] = min(50.0, v_in[vms[1]] * 1.45 + 1.0)
            elif df < -0.002 and len(vms) == 2:
                v_out[vms[0]] = max(0.3, v_out[vms[0]] * 0.92); v_in[vms[1]] = max(0.3, v_in[vms[1]] * 0.90)
        v_out = [0.97 * w + 0.045 for w in v_out]; v_in = [0.97 * w + 0.045 for w in v_in]
        if imp:
            imp.sort(key=lambda x: -x[0]); _, bmv, bsf, bsla = imp[0]; merged, used, mc = {}, set(), 0
            for _, mv, _, _ in imp:
                if any(v in used for v in mv[1]): continue
                merged.update(mv[2]); used.update(mv[1]); mc += 1
            if mc >= 2 and evaluate.remaining > 0:
                qm = [merged.get(v, best_qs[v]) for v in range(m)]
                rm = evaluate([queues_to_sol(qm, n)])[0]
                if rm.feasible and rm.fitness is not None:
                    if sla_focus:
                        _, ms, msf = surr_score(merged)
                        if (rm.fitness < bsf and ms <= cur_sla * 1.02 + 0.0012) or (rm.fitness == bsf and ms < bsla - 0.0002 and msf <= cur_sf + 0.0004):
                            best_qs, best_f = qm, rm.fitness
                            resync(); continue
                    elif rm.fitness < bsf:
                        best_qs, best_f = qm, rm.fitness
                        resync(); continue
            for v, qv in bmv[2].items(): best_qs[v] = qv
            best_f = bsf
            resync()
    mdl.set_mode(mdl.default_sig, 1.0)
    return best_qs, best_f


def solve(p, evaluate, rng):
    start_clock(p)
    stop, n, m, budget = 0.88 * p.cpu_limit_s, p.n, p.m, p.budget
    r_search = random.Random(rng.randrange(1 << 30))
    mdl, ident = Surrogate(p, sigma=0.35), GrayBoxID(p)
    q_bfs0 = construct_bfs(mdl)
    q0, _ = hybrid_search(mdl, min(stop * 0.04, clock() + 0.30), r_search, init_qs=construct_mct(mdl), t0_fac=0.006, do_vnd=False)
    init_c = [q0, q_bfs0][:evaluate.remaining]
    init_r = evaluate([queues_to_sol(q, n) for q in init_c])
    bi = min(range(len(init_r)), key=lambda x: init_r[x].fitness if init_r[x].feasible else math.inf)
    best_qs, best_f = [list(q) for q in init_c[bi]], init_r[bi].fitness
    archive = [(r.fitness, mdl.expected_sla(q), [list(x) for x in q]) for q, r in zip(init_c, init_r) if r.feasible and r.fitness is not None]

    # Precompute static probe tables (nominal cost_rate) for RNG-isolated Adaptive Rotating Probes
    nom_cr = [p.rate[j] / p.mips[j] for j in range(m)]
    by_cr = sorted(range(m), key=lambda j: (nom_cr[j], j))
    mid_v = max(1, m // 2)
    low_vms, high_vms = by_cr[:mid_v], by_cr[mid_v:]
    c_tiers, e_tiers, lo_el, hi_el = [], [], [], []
    for i in range(n):
        el = sorted(mdl.eligible[i], key=lambda j: (nom_cr[j], j))
        cmin, cmax = nom_cr[el[0]], nom_cr[el[-1]]
        c_tiers.append([j for j in el if nom_cr[j] <= cmin * 1.05])
        e_tiers.append([j for j in el if nom_cr[j] >= cmax * 0.95])
        h = max(1, len(el) // 2)
        lo_el.append(el[:h]); hi_el.append(el[h:] if len(el) > h else el)
    probe_pr = [-d for d in p.deadline] if p.deadline is not None else list(range(n))
    probe_idx = ext_idx = mid_idx = 0

    def run_probes(k, pure_L=False):
        nonlocal probe_idx, ext_idx, mid_idx
        k = min(k, evaluate.remaining)
        if k <= 0: return
        clean_mode = pure_L or (ident.locked and not ident.used_beta)
        noisy_locked = ident.locked and ident.used_beta
        probes = []
        for _ in range(k):
            t = probe_idx; probe_idx += 1
            mod = t % 20
            is_mid = (mod in (3, 10, 17)) if clean_mode else ((mod & 1) == 1 if noisy_locked else (mod % 3 == 1))
            if not is_mid:
                rot = ext_idx; ext_idx += 1
                a = []
                for i in range(n):
                    if rng.random() < 0.5:
                        ct = c_tiers[i]; wc = min(2, len(ct)); o = rot % len(ct)
                        a.append(ct[(o + rng.randrange(wc)) % len(ct)])
                    else:
                        et = e_tiers[i]; a.append(et[rot % len(et)])
            else:
                rot = mid_idx; mid_idx += 1
                v_lo1 = low_vms[rot % len(low_vms)]
                v_lo2 = low_vms[(rot + 1) % len(low_vms)]
                v_hi = high_vms[rot % len(high_vms)]
                a = []
                for i in range(n):
                    es = mdl.elig_sets[i]
                    if rng.random() < 0.5:
                        if v_lo1 in es and v_lo2 in es: a.append(v_lo1 if rng.random() < 0.5 else v_lo2)
                        elif v_lo1 in es: a.append(v_lo1)
                        elif v_lo2 in es: a.append(v_lo2)
                        else: lo = lo_el[i]; a.append(lo[rot % len(lo)])
                    else:
                        if v_hi in es: a.append(v_hi)
                        else: hi = hi_el[i]; a.append(hi[rot % len(hi)])
            probes.append((a, probe_pr))
        for (a, pr_i), res in zip(probes, evaluate(probes)):
            if res.feasible and res.fitness is not None: ident.add_obs(a, pr_i, res.fitness)

    def fit_upd(t_b, iters, max_obs=None, allow_b=True):
        Lh, mh = ident.fit(min(stop * 0.82, clock() + t_b), iters, max_obs, allow_b)
        if not math.isfinite(ident.rel_val):
            return
        if ident.rel_val > 0.14 or (len(ident.hist) < n and ident.rel_val > ident.val_s0_rel * 0.92):
            mdl.set_params(ident.L_est * np.exp(ident.u_prior), ident.mips_nom, 0.25, 1.0)
        else:
            mdl.set_params(Lh, mh, ident.sig_vec, 1.0)

    def submit(cands):
        nonlocal best_qs, best_f
        cands = cands[:evaluate.remaining]
        if not cands: return
        for q, r in zip(cands, evaluate([queues_to_sol(q, n) for q in cands])):
            if r.feasible and r.fitness is not None:
                archive.append((r.fitness, mdl.expected_sla(q), [list(x) for x in q]))
                if r.fitness < best_f: best_f, best_qs = r.fitness, [list(x) for x in q]

    def surr_fit(qs):
        st = [mdl.vm_stats(j, qs[j]) for j in range(m)]
        M = max(s[0] for s in st); c = sum(s[1] for s in st)
        ls = [s[2] for s in st]; sl = sum(ls)
        di = (max(ls) - min(ls)) / (sl / m) if sl > 0.0 else 0.0
        f = mdl.wM * M + mdl.wC * c + mdl.wI * di + mdl.wSt * sum(s[3] for s in st) + mdl.wSl * sum(s[4] for s in st)
        if mdl.wR: f += mdl.wR * sum(s[5] for s in st)
        if mdl.D and M > mdl.D: f += mdl.lam * (M - mdl.D) / mdl.D
        if mdl.Cmax and c > mdl.Cmax: f += mdl.lam * (c - mdl.Cmax) / mdl.Cmax
        return f

    def run_wave(tot_t, warm=False):
        cands, lm = [], (2.0 if (mdl.D or mdl.Cmax) else 1.0)
        sig_d = mdl.default_sig
        if not warm:
            mdl.set_mode(sig_d, 1.0, lm)
            q_mct = construct_mct(mdl)
            q_a, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.48), r_search, q_mct, t0_fac=0.0055)
            mdl.set_mode(0.0, 1.0, lm)
            q_s, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.18), r_search, q_a, t0_fac=0.0018)
            mdl.set_mode(sig_d, 2.4, lm)
            q_bfs = construct_bfs(mdl)
            q_b, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.34), r_search, q_bfs, t0_fac=0.0045)
            cands.extend([q_a, q_s, q_b])
        else:
            mdl.set_mode(1.0, 1.0, lm)
            q_mct = construct_mct(mdl)
            use_fresh = (surr_fit(q_mct) < surr_fit(best_qs) * 1.015) or (ident.used_beta and surr_fit(q_mct) < surr_fit(best_qs) * 1.05)
            seed_qs = q_mct if use_fresh else best_qs
            t0_w = 0.0050 if use_fresh else 0.0025
            if mdl.expected_sla(seed_qs) < 0.008:
                mdl.set_mode(sig_d, 1.0, lm); q1, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.55), r_search, seed_qs, t0_fac=t0_w)
                mdl.set_mode(0.0, 1.0, lm); q2, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.45), r_search, q1, t0_fac=0.0015)
                cands.extend([q1, q2])
            else:
                # Track 1+2: Deep Bayesian & Sharp Pure Fitness (pushes Q -> 99-100!)
                mdl.set_mode(1.0, 1.0, lm)
                q_pure, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.40), r_search, seed_qs, t0_fac=t0_w)
                mdl.set_mode(0.0, 1.0, lm)
                q_sharp, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.18), r_search, q_pure, t0_fac=0.0016)
                cands.extend([q_pure, q_sharp])
                # Track 3: Calibrated Fisher 3-Stage Compliance Ladder (pushes K up reliably on estimated L_hat!)
                mdl.set_mode(1.0, 6.5, lm)
                q_c1, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.18), r_search, q_pure, t0_fac=0.0028, do_vnd=True)
                mdl.set_mode(1.0, 3.2, lm)
                q_c2, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.14), r_search, q_c1, t0_fac=0.0018, do_vnd=True)
                mdl.set_mode(1.0, 1.8, lm)
                q_c3, _ = hybrid_search(mdl, min(stop, clock() + tot_t * 0.10), r_search, q_c2, t0_fac=0.0012, do_vnd=True)
                cands.extend([q_c1, q_c2, q_c3])
        submit(cands)

    cp10, cp25, cp50 = math.ceil(0.10 * budget), math.ceil(0.25 * budget), math.ceil(0.50 * budget)
    if cp10 >= int(1.45 * (n + m)):
        c1 = int(1.60 * (n + m)) if n < 700 else int(1.40 * (n + m))
        run_probes(min(c1, cp10 - evaluate.used - 10))
        fit_upd(min(stop * 0.30, 12.0 if n >= 700 else 8.8), 12, c1, True)
        run_wave(min(stop * 0.19, 6.8), False)
        fe_left10 = min(32, cp10 - evaluate.used)
        if fe_left10 > 0 and clock() < stop * 0.55:
            best_qs, best_f = oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, min(stop * 0.55, clock() + 0.50), fe_left10, False)
            archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))
        # Adaptive c2: 1.90*(n+m) for n>=700 Noisy-MIPS (fast full convergence!), 2.30*(n+m) for Clean-MIPS!
        c2 = int(2.60 * (n + m)) if n < 700 else int((1.90 if ident.used_beta else 2.30) * (n + m))
        run_probes(min(max(0, c2 - len(ident.hist)), cp25 - evaluate.used - 6))
        t_w2 = min(stop * 0.30, 11.5 if n >= 700 else 6.8) if ident.used_beta else min(stop * 0.22, 8.2 if n >= 700 else 5.5)
        fit_upd(t_w2, 14 if ident.used_beta else 10, c2, True)
    else:
        c1, c2 = (int(1.45 * (n + m)), int(1.90 * (n + m))) if n < 700 else (int(1.30 * (n + m)), int(1.55 * (n + m)))
        # Wave 1 (before 10%): clean u-only ID + LPT-MCT anchor + search + mini True-Oracle Polish!
        pol10 = min(20, max(8, int(0.08 * cp10)))
        run_probes(max(0, cp10 - evaluate.used - pol10 - 4), pure_L=True)
        fit_upd(min(stop * 0.14, 3.8 if n >= 700 else 2.8), 9, None, False)
        lm, tw1 = (2.0 if (mdl.D or mdl.Cmax) else 1.0), min(stop * 0.13, 2.5)
        qm1 = construct_mct(mdl)
        mdl.set_mode(1.0, 1.2, lm)
        qr, _ = hybrid_search(mdl, min(stop, clock() + tw1 * 0.58), r_search, qm1, t0_fac=0.0052)
        mdl.set_mode(0.0, 1.0, lm)
        qs1, _ = hybrid_search(mdl, min(stop, clock() + tw1 * 0.42), r_search, qr, t0_fac=0.0022)
        submit([qm1, qr, qs1])
        fe_left10 = cp10 - evaluate.used
        if fe_left10 > 0 and clock() < stop * 0.40:
            best_qs, best_f = oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, min(stop * 0.40, clock() + 0.65), fe_left10, False)
            archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))

        # Wave 2 (before 25%): overdetermined Joint (L, MIPS) + warm/fresh search + mini True-Oracle Polish!
        pol25 = min(44, max(16, int(0.12 * (cp25 - cp10))))
        run_probes(max(0, cp25 - evaluate.used - pol25 - 4))
        fit_upd(min(stop * 0.25, 9.2 if n >= 700 else 5.5), 12, c1, True)
        tw2 = min(stop * 0.16, 3.6)
        qm2 = construct_mct(mdl)
        mdl.set_mode(1.0, 1.0, lm)
        qa2, _ = hybrid_search(mdl, min(stop, clock() + tw2 * 0.48), r_search, qm2, t0_fac=0.0050)
        qb2, _ = hybrid_search(mdl, min(stop, clock() + tw2 * 0.30), r_search, best_qs, t0_fac=0.0025)
        mdl.set_mode(1.0, 2.4, lm)
        qc2, _ = hybrid_search(mdl, min(stop, clock() + tw2 * 0.22), r_search, construct_bfs(mdl), t0_fac=0.0040)
        submit([qm2, qa2, qb2, qc2])
        fe_left25 = cp25 - evaluate.used
        if fe_left25 > 0 and clock() < stop * 0.65:
            best_qs, best_f = oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, min(stop * 0.65, clock() + 0.90), fe_left25, False)
            archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))

        # Wave 3 (before 50%): ultra-sharp refit
        run_probes(max(0, min(c2 - len(ident.hist), cp50 - evaluate.used - 6)))
        fit_upd(min(stop * 0.20, 7.8 if n >= 700 else 4.5), 11 if ident.used_beta else 9, c2, True)

    # Noisy-MIPS convergence safety net: finish LM if still above 0.0035 rel_val (crushes seed variance!)
    if ident.used_beta and ident.rel_val > 0.0035 and clock() < stop * 0.66:
        fit_upd(min(stop * 0.14, 4.5), 6, len(ident.hist), True)

    sf = 0.72 if ident.rel_val < 0.008 else (0.58 if ident.rel_val < 0.025 else 0.42)
    run_wave(max(0.5, stop - clock()) * sf, True)

    # Dual-Track Surrogate-Screened True-Oracle Polish + Consistency-Safe Pareto Selection
    archive = [(rf, mdl.expected_sla(q), q) for rf, _, q in archive]
    comp = None
    if mdl.dl is not None and ident.rel_val < 0.06:
        bs_base = mdl.expected_sla(best_qs)
        bc_sc = best_f + 0.55 * bs_base
        for rf, rs, q in archive:
            if rf <= best_f * 1.010 and rs < bs_base * 0.92:
                sc_c = rf + 0.55 * rs
                if sc_c < bc_sc: bc_sc, comp = sc_c, (rf, rs, q)
    rt, rfe = max(0.0, stop - clock()), evaluate.remaining
    if comp is not None and rt > 0.6 and rfe > 80:
        best_qs, best_f = oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, clock() + rt * 0.55, int(rfe * 0.55), False)
        archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))
        c_qs, c_f = oracle_polish(p, mdl, [list(x) for x in comp[2]], comp[0], evaluate, r_search, stop, None, True, 0.0 if ident.rel_val < 0.004 else 1.0)
        archive.append((c_f, mdl.expected_sla(c_qs), [list(x) for x in c_qs]))
        if c_f < best_f: best_f, best_qs = c_f, c_qs
    else:
        best_qs, best_f = oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, stop, None, False)
        archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))

    sw, mr = (0.54, 1.0058) if ident.rel_val < 0.04 else (0.25, 1.0030)
    final_qs, bpx = best_qs, best_f + sw * mdl.expected_sla(best_qs)
    for rf, rs, q in archive:
        if rf <= best_f * mr and rf + sw * rs < bpx - 1e-6: bpx, final_qs = rf + sw * rs, q

    print(json.dumps({'method': 'gbo_dlns_v4', 'FE': evaluate.used, 'obs': len(ident.hist),
                      'rel_val': round(ident.rel_val, 4), 'sig_m': mdl.default_sig, 'used_beta': ident.used_beta,
                      'best_f': best_f, 'cpu_s': round(time.process_time(), 2)}), file=sys.stderr, flush=True)
    return queues_to_sol(final_qs, n)


if __name__ == '__main__':
    run(solve)
