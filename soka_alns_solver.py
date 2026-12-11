"""SOKA-ALNS: Compact Fast-DMI + Unified Block-LM + Hybrid ALNS-Ejection (2-for-1 & 3-Cycle)
+ Fast Incremental True-Oracle Pareto Polish (stdlib + numpy only, <100MB RAM).
"""
import os
for _v in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_v] = '1'

import bisect, json, math, random, sys, time
import numpy as np
from soka_sdk import run

_CLK = None
_S2 = 0.7071067811865475
_IP = 0.3989422804014327


def start_clock(p):
    global _CLK
    _CLK = (time.monotonic(), p.cpu_limit_s / max(p.time_limit_s, 1e-9))


def clock():
    cpu = time.process_time()
    return cpu if _CLK is None else max(cpu, (time.monotonic() - _CLK[0]) * _CLK[1])


def _cdf(ws):
    c, a = [], 0.0
    for w in ws: a += w; c.append(a)
    return c


def insert_edd(q, i, dl):
    if dl is None: return q + [i]
    di, lo, hi = dl[i], 0, len(q)
    while lo < hi:
        mid = (lo + hi) >> 1
        if (dl[q[mid]], q[mid]) < (di, i): lo = mid + 1
        else: hi = mid
    return q[:lo] + [i] + q[lo:]


def queues_to_sol(qs, n):
    a, pr = [0] * n, [0] * n
    for j, q in enumerate(qs):
        for pos, i in enumerate(q): a[i], pr[i] = j, pos
    return a, pr


def _extrema(stats, m):
    m1 = m2 = m3 = -1.0; mi1 = mi2 = -1
    h1 = h2 = h3 = -1.0; hi1 = hi2 = -1
    l1 = l2 = l3 = 1e300; li1 = li2 = -1
    for j in range(m):
        mk, _, ld = stats[j][0], stats[j][1], stats[j][2]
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


def _base_ex(tp, j, k=-1):
    bm = tp[0][0] if (tp[0][1] != j and tp[0][1] != k) else (tp[1][0] if (tp[1][1] != j and tp[1][1] != k) else tp[2])
    bh = tp[6][0] if (tp[6][1] != j and tp[6][1] != k) else (tp[7][0] if (tp[7][1] != j and tp[7][1] != k) else tp[8])
    bl = tp[3][0] if (tp[3][1] != j and tp[3][1] != k) else (tp[4][0] if (tp[4][1] != j and tp[4][1] != k) else tp[5])
    return bm, bh, bl


class FastModel:
    """Fast O(1) incremental 1/2-PE surrogate with Fisher Gaussian SLA risk & Moore-Hodgson."""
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
            if k not in tmap: tmap[k] = len(self.elig_tiers); self.elig_tiers.append(el)
            self.t_tier[i] = tmap[k]
        self.sig_vec = [float(sigma)] * self.n
        self.sigma = self.default_sig = 1.0 if sigma > 0.0 else 0.0
        self._rebuild_tables()
        self.set_params(self.L, self.mips, self.sig_vec, self.sigma)

    def _rebuild_tables(self):
        self.cost_rate = [self.rate[j] / self.mips[j] for j in range(self.m)]
        ew = [c * c for c in self.cost_rate]; cw = [1.0 / (c * c + 1e-18) for c in self.cost_rate]; fw = [x * x for x in self.mips]
        self.exp_c, self.cheap_c, self.fast_c = _cdf(ew), _cdf(cw), _cdf(fw)
        self.tiers = [(el, _cdf([cw[v] for v in el]), _cdf([fw[v] for v in el])) for el in self.elig_tiers]

    def set_params(self, L, mips=None, sig_vec=None, sigma=1.0):
        self.L = [float(x) for x in L]
        if mips is not None: self.mips = [float(x) for x in mips]; self._rebuild_tables()
        self.et = [[self.L[i] / self.mips[j] for i in range(self.n)] for j in range(self.m)]
        if sig_vec is not None:
            self.sig_vec = [float(sig_vec)] * self.n if isinstance(sig_vec, (int, float)) else [float(x) for x in sig_vec]
        sv = self.sig_vec
        self.ve = [[(sv[i] * self.et[j][i]) ** 2 for i in range(self.n)] for j in range(self.m)]
        self.sigma = self.default_sig = float(sigma)

    def set_mode(self, sigma=None, sla_mult=1.0, lam_mult=1.0):
        self.sigma = self.default_sig if sigma is None else float(sigma)
        self.wSt, self.wSl, self.lam = self.base_wSt * sla_mult, self.base_wSl * sla_mult, self.base_lam * lam_mult

    def obj(self, M, cost, mx, mn, sum_l, td, lt, rp):
        di = (mx - mn) / (sum_l / self.m) if sum_l > 0.0 else 0.0
        f = self.wM * M + self.wC * cost + self.wI * di + self.wSt * td + self.wSl * lt
        if self.wR: f += self.wR * rp
        if self.D and M > self.D: f += self.lam * (M - self.D) / self.D
        if self.Cmax and cost > self.Cmax: f += self.lam * (cost - self.Cmax) / self.Cmax
        return f

    def vm_stats(self, j, q):
        et, dl, pe, sig = self.et[j], self.dl, self.pes[j], self.sigma
        busy = tard = late = resp = 0.0
        if pe == 1:
            t = v = 0.0; ve = self.ve[j] if (dl is not None and sig > 0.0) else None
            for i in q:
                e = et[i]; t += e; busy += e; resp += t
                if dl is not None:
                    if ve is None:
                        d = t - dl[i]
                        if d > 0.0:
                            tard += d
                            if d > 0.05: late += 1.0
                    else:
                        v += ve[i]; sd = sig * math.sqrt(v); z = (t - dl[i] - 0.05) / (sd + 1e-9)
                        if z > -3.5:
                            if z > 4.5: late += 1.0; tard += t - dl[i] - 0.05
                            else:
                                pl = 0.5 * (1.0 + math.erf(z * _S2))
                                late += pl; tard += sd * (z * pl + _IP * math.exp(-0.5 * z * z))
            mk = t
        else:
            f0 = f1 = v0 = v1 = 0.0; ve = self.ve[j] if (dl is not None and sig > 0.0) else None
            for i in q:
                e = et[i]; busy += e
                if f0 <= f1:
                    f0 += e; t = f0
                    if ve is not None: v0 += ve[i]; vv = v0
                else:
                    f1 += e; t = f1
                    if ve is not None: v1 += ve[i]; vv = v1
                resp += t
                if dl is not None:
                    if ve is None:
                        d = t - dl[i]
                        if d > 0.0:
                            tard += d
                            if d > 0.05: late += 1.0
                    else:
                        sd = sig * math.sqrt(vv); z = (t - dl[i] - 0.05) / (sd + 1e-9)
                        if z > -3.5:
                            if z > 4.5: late += 1.0; tard += t - dl[i] - 0.05
                            else:
                                pl = 0.5 * (1.0 + math.erf(z * _S2))
                                late += pl; tard += sd * (z * pl + _IP * math.exp(-0.5 * z * z))
            mk = f0 if f0 >= f1 else f1
        return (mk, busy * self.rate[j], busy / pe, tard, late, resp)

    def order_vm(self, j, q):
        st = self.vm_stats(j, q)
        if self.dl is None or len(q) <= 1 or st[4] <= 0.005: return q, st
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
        cand = [i for i in edd if i in on_set] + sorted(delayed, key=lambda i: (-et[i] if pe > 1 else et[i], dl[i]))
        stm = self.vm_stats(j, cand)
        return (cand, stm) if (self.wM * stm[0] + self.wSt * stm[3] + self.wSl * stm[4]) < (
            self.wM * st[0] + self.wSt * st[3] + self.wSl * st[4]) else (q, st)

    def find_late(self, qs, stats):
        if self.dl is None: return []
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

    def eval_qs(self, qs):
        st = [self.vm_stats(j, qs[j]) for j in range(self.m)]
        ls = [s[2] for s in st]
        return self.obj(max(s[0] for s in st), sum(s[1] for s in st), max(ls), min(ls), sum(ls),
                        sum(s[3] for s in st), sum(s[4] for s in st), sum(s[5] for s in st))

    def expected_sla(self, qs, sig_scale=1.0):
        old = self.sigma; self.sigma = float(sig_scale)
        M = cost = tard = late = 0.0
        for j in range(self.m):
            s = self.vm_stats(j, qs[j])
            if s[0] > M: M = s[0]
            cost += s[1]; tard += s[3]; late += s[4]
        self.sigma = old
        sla = (tard / self.n / self.Mn + late / self.n) if self.dl is not None else 0.0
        pen = (max(0.0, M - self.D) / self.D if self.D else 0.0) + (max(0.0, cost - self.Cmax) / self.Cmax if self.Cmax else 0.0)
        return sla + self.base_lam * pen


def construct(mdl, mode='mct'):
    """Unified constructor: 'mct' (LPT-MCT), 'cmct' (Joint Cost+Makespan+SLA), 'edd', or 'bfs'."""
    qs, free, dl = [[] for _ in range(mdl.m)], [[0.0] * c for c in mdl.pes], mdl.dl
    if mode == 'mct':
        for i in sorted(range(mdl.n), key=lambda x: -mdl.L[x]):
            bj = min(mdl.eligible[i], key=lambda j: min(free[j]) + mdl.et[j][i])
            c = 0 if (len(free[bj]) == 1 or free[bj][0] <= free[bj][1]) else 1
            free[bj][c] += mdl.et[bj][i]; qs[bj].append(i)
        return [mdl.order_vm(j, sorted(q, key=lambda i: (dl[i], mdl.et[j][i], i)))[0] for j, q in enumerate(qs)] if dl else qs
    if mode == 'cmct':
        cur_M = 0.0; wM, wC, wSl = mdl.wM, mdl.wC, mdl.base_wSl
        for i in sorted(range(mdl.n), key=lambda x: -mdl.L[x]):
            bj, bc, bsc = -1, 0, 1e300
            for j in mdl.eligible[i]:
                c = 0 if (len(free[j]) == 1 or free[j][0] <= free[j][1]) else 1
                e = mdl.et[j][i]; fin = free[j][c] + e
                sc = wM * (fin if fin > cur_M else cur_M) + wC * (e * mdl.rate[j]) + (wSl * 2.0 if (dl is not None and fin > dl[i] + 0.05) else 0.0) + 1e-6 * fin
                if sc < bsc: bsc, bj, bc = sc, j, c
            free[bj][bc] += mdl.et[bj][i]
            if free[bj][bc] > cur_M: cur_M = free[bj][bc]
            qs[bj].append(i)
        return [mdl.order_vm(j, sorted(q, key=lambda i: (dl[i], mdl.et[j][i], i)))[0] for j, q in enumerate(qs)] if dl else qs
    if mode == 'edd':
        for i in sorted(range(mdl.n), key=lambda x: (dl[x] if dl else x, mdl.L[x])):
            bj, bc, bf = -1, 0, 1e300
            for j in mdl.eligible[i]:
                c = 0 if (len(free[j]) == 1 or free[j][0] <= free[j][1]) else 1
                fin = free[j][c] + mdl.et[j][i]
                if fin < bf: bf, bj, bc = fin, j, c
            free[bj][bc] += mdl.et[bj][i]; qs[bj].append(i)
        return [mdl.order_vm(j, q)[0] for j, q in enumerate(qs)]
    v_acc, sig = [[0.0] * c for c in mdl.pes], mdl.sigma
    for i in sorted(range(mdl.n), key=lambda x: (dl[x] if dl else x, -mdl.L[x])):
        bj, bc, bkey, bany = -1, 0, None, None
        for j in mdl.eligible[i]:
            c = 0 if (len(free[j]) == 1 or free[j][0] <= free[j][1]) else 1
            fin = free[j][c] + mdl.et[j][i]
            if bany is None or fin < bany[0]: bany = (fin, j, c)
            if dl is not None:
                buf = 0.55 * sig * math.sqrt(v_acc[j][c] + mdl.ve[j][i]) if sig > 0.0 else 0.0
                if fin + buf <= dl[i] + 0.05:
                    key = (mdl.cost_rate[j], -fin)
                    if bkey is None or key < bkey: bkey, bj, bc = key, j, c
        if bj < 0: _, bj, bc = bany
        free[bj][bc] += mdl.et[bj][i]; v_acc[bj][bc] += mdl.ve[bj][i]; qs[bj].append(i)
    return [mdl.order_vm(j, q)[0] for j, q in enumerate(qs)]


class SystemID:
    """2-Stage Fast Direct MIPS ID + Unified Log-Space LM (Full & Active-Set)."""
    def __init__(self, p):
        self.n, self.m = p.n, p.m
        self.L_est = np.array(p.est_length, float)
        self.mips_nom = np.array(p.mips, float); self.inv_mips = 1.0 / self.mips_nom
        self.rate = np.array(p.rate, float); self.pes = np.array(p.pes, np.int64); self.inv_pes = 1.0 / self.pes.astype(float)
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
        self.mips_fixed, self.warm_fit, self.K_t = False, False, 1
        self.val_rmse, self.rel_val, self.val_s0_rel = math.inf, 1.0, 1.0
        self.sig_vec, self._diag_u, self.u_prior = np.full(self.n, 0.35), None, np.zeros(self.n)

    def _pack_obs(self, assign, prio, y):
        a = np.asarray(assign, np.int64)
        pr = np.arange(self.n, dtype=float) if prio is None else np.asarray(prio, float)
        order = np.lexsort((self.ids, pr, a)); a_s = a[order]
        ns = np.empty(self.n, bool); ns[0] = True; ns[1:] = a_s[1:] != a_s[:-1]
        starts = np.flatnonzero(ns); ends = np.r_[starts[1:], self.n]
        seg_vm, seg_id = a_s[starts], np.cumsum(ns) - 1
        vspan = {j: (s0, s1) for s0, s1, j in zip(starts.tolist(), ends.tolist(), seg_vm.tolist())}
        msegs = [(s0, s1, j) for j, (s0, s1) in vspan.items() if j in self.multi_vms]
        return (order, a_s, starts, ends, seg_vm, seg_id, vspan, msegs, self.inv_mips[a_s],
                self.rate[a_s], self.inv_pes[a_s], self.pes[a_s] == 1,
                None if self.dl is None else self.dl[order], self.L_est[order], float(y))

    def add_obs(self, assign, prio, y):
        self.hist.append(self._pack_obs(assign, prio, y))

    def _eval_grad(self, alpha, beta, obs, tau, grad=True, fit_b=False):
        order, a_s, starts, ends, seg_vm, seg_id, vspan, msegs, im_s, rt_s, ip_s, is1, dl_s, Le_s, _ = obs
        et_s = (Le_s * alpha[order]) * im_s * beta[a_s]
        cs = np.cumsum(et_s); fin_s = cs - (cs[starts] - et_s[starts])[seg_id]
        C = np.zeros(self.m); C[seg_vm] = fin_s[ends - 1]; mpe = {}
        for s0, s1, j in msegs:
            f0 = f1 = 0.0; p0, p1, fl = [], [], []
            for idx, e in enumerate(et_s[s0:s1].tolist()):
                if f0 <= f1:
                    f0 += e; fl.append(f0)
                    if grad: p0.append(idx)
                else:
                    f1 += e; fl.append(f1)
                    if grad: p1.append(idx)
            fin_s[s0:s1] = fl; C[j] = f0 if f0 >= f1 else f1
            if grad: mpe[j] = (s0, s1, f0, f1, p0, p1)
        j_max = int(np.argmax(C)); M = float(C[j_max]); cost = float(np.dot(et_s, rt_s))
        B = np.zeros(self.m); B[seg_vm] = (cs[ends - 1] - (cs[starts] - et_s[starts])) * self.inv_pes[seg_vm]
        mB = float(B.mean()); bmax, bmin = int(np.argmax(B)), int(np.argmin(B))
        DI = (B[bmax] - B[bmin]) / mB if mB > 0.0 else 0.0
        F = self.wM * M / self.Mn + self.wC * cost / self.Cn + self.wI * DI
        if self.wR: F += self.wR * float(fin_s.mean()) / self.Mn
        if self.wS and dl_s is not None:
            lat = fin_s - dl_s
            F += self.wS * (float(np.maximum(0.0, lat).mean()) / self.Mn + float((lat > 0.05).mean()))
        wCe, wMe = self.wC / self.Cn, self.wM / self.Mn
        if self.Cmax and cost > self.Cmax: F += self.lam * (cost - self.Cmax) / self.Cmax; wCe += self.lam / self.Cmax
        if self.D and M > self.D: F += self.lam * (M - self.D) / self.D; wMe += self.lam / self.D
        if not grad: return F, None, None
        ge = wCe * rt_s
        if j_max in mpe:
            s0, s1, f0, f1, p0, p1 = mpe[j_max]; gl = [0.0] * (s1 - s0)
            for idx in (p0 if f0 >= f1 else p1): gl[idx] = wMe
            ge[s0:s1] += gl
        elif j_max in vspan: s0, s1 = vspan[j_max]; ge[s0:s1] += wMe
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
                df_seg, ge_seg = df[s0:s1], ge[s0:s1]
                if p0: pa = np.asarray(p0, np.intp); ge_seg[pa] += np.cumsum(df_seg[pa][::-1])[::-1]
                if p1: pb = np.asarray(p1, np.intp); ge_seg[pb] += np.cumsum(df_seg[pb][::-1])[::-1]
        gus = ge * et_s; gu = np.empty(self.n); gu[order] = gus
        if fit_b:
            csg = np.cumsum(gus); gv = np.zeros(self.m); gv[seg_vm] = csg[ends - 1] - (csg[starts] - gus[starts])
            return F, gu, gv
        return F, gu, None

    def _rmse(self, u, v, obs_list):
        a, b = np.exp(u), np.exp(v)
        return math.sqrt(sum((o[14] - self._eval_grad(a, b, o, 5.0, False)[0]) ** 2 for o in obs_list) / max(1, len(obs_list)))

    def direct_mips_id(self, p, evaluate, stop_t):
        """2-Stage Fast Direct MIPS ID: 8-FE Clean screen -> Cross-Tier Anchor DMI only if noisy."""
        n, m, ram_req, vm_ram = self.n, self.m, p.ram_req, p.ram
        tier_map, t_tier = {}, np.zeros(n, dtype=np.int64)
        for i in range(n):
            mr = min(vm_ram[j] for j in range(m) if vm_ram[j] >= ram_req[i])
            if mr not in tier_map: tier_map[mr] = len(tier_map)
            t_tier[i] = tier_map[mr]
        K_t = self.K_t = len(tier_map); max_ram = max(vm_ram)
        lower_rams = sorted(r for r in tier_map if r < max_ram)[:5]
        if evaluate.remaining < min(m + 12, 12) + 20: return False
        pr = [-float(d) for d in p.deadline] if p.deadline is not None else list(range(n))
        elig_lists = [p.eligible_vms(i) for i in range(n)]

        def make_p(k, r_cap=None):
            lim_r = vm_ram[k] if r_cap is None else r_cap; a = [0] * n; bg = 0
            for i in range(n):
                if ram_req[i] <= lim_r: a[i] = k
                else:
                    el = [j for j in elig_lists[i] if j != k]
                    a[i] = el[bg % len(el)] if el else elig_lists[i][0]; bg += 1
            return (a, pr)

        def solve_tiny(obs_l, fit_v, u_t0, v0, iters):
            T = len(obs_l); dim = K_t + (m if fit_v else 0)
            ym = max(0.20, float(np.median([o[14] for o in obs_l])))
            ut, v, J, res, damp, rmse = u_t0.copy(), v0.copy(), np.empty((T, dim)), np.empty(T), 0.02, math.inf
            for it in range(iters):
                if clock() >= stop_t: break
                a, b, tau = np.exp(ut[t_tier]), np.exp(v), max(2.2, 16.0 * (0.60 ** it))
                for ti, o in enumerate(obs_l):
                    Fh, gu, gv = self._eval_grad(a, b, o, tau, True, fit_v)
                    J[ti, :K_t] = np.bincount(t_tier, weights=gu, minlength=K_t)
                    if fit_v: J[ti, K_t:] = gv
                    res[ti] = o[14] - Fh
                rmse = float(np.sqrt(np.mean(res * res)))
                if rmse < 0.0003 * ym: break
                JTJ, JTr = J.T @ J, J.T @ res; diag = np.diag(JTJ).copy()
                pd = np.full(dim, 1e-5 * ym * ym); td = np.zeros(dim)
                if fit_v: pd[K_t:], td[K_t:] = 1e-4 * ym * ym, v
                try: step = np.linalg.solve(JTJ + np.diag(damp * diag + pd), JTr - pd * td)
                except np.linalg.LinAlgError: damp = min(10.0, damp * 5.0); continue
                step[:K_t] = np.clip(step[:K_t], -0.8, 0.8)
                if fit_v: step[K_t:] = np.clip(step[K_t:], -0.35, 0.35)
                br, bu, bv, acc = rmse, ut, v, False
                for lr in (1.0, 0.5, 0.25):
                    utn = np.clip(ut + lr * step[:K_t], math.log(0.05), math.log(15.0))
                    if fit_v:
                        vn = np.clip(v + lr * step[K_t:], math.log(0.55), math.log(1.85))
                        vm = float(np.mean(vn)); vn -= vm; utn = np.clip(utn + vm, math.log(0.05), math.log(15.0))
                    else: vn = v
                    rn = self._rmse(utn[t_tier], vn, obs_l)
                    if rn < br:
                        br, bu, bv, acc = rn, utn, vn, True
                        if lr == 1.0 and rn < rmse * 0.85: break
                if acc: ut, v = bu, bv; damp = max(1e-5, damp * 0.5)
                else: damp = min(10.0, damp * 5.0)
            return ut, v, rmse / ym

        n_scr = min(m, max(8, K_t + 4)); by_cls, scr_vms = {}, []
        for j in range(m):
            by_cls.setdefault((vm_ram[j], round(float(self.mips_nom[j]), 1), round(float(self.rate[j]), 4), int(self.pes[j])), []).append(j)
        for js in by_cls.values():
            if len(scr_vms) < n_scr: scr_vms.append(js[0])
        for j in list(range(0, m, max(1, m // max(1, n_scr)))) + list(range(m)):
            if len(scr_vms) >= n_scr: break
            if j not in scr_vms: scr_vms.append(j)
        scr_p = [make_p(k) for k in scr_vms]
        obs_s = [self._pack_obs(a, pi, r.fitness) for (a, pi), r in zip(scr_p, evaluate(scr_p)) if r.feasible and r.fitness is not None]
        if len(obs_s) < 4: return False
        s_init = float(np.clip(np.median([o[14] for o in obs_s]) / max(np.median([self._eval_grad(np.ones(n), np.ones(m), o, 5.0, False)[0] for o in obs_s]), 1e-6), 0.12, 4.0))
        ut_c, _, rc = solve_tiny(obs_s, False, np.full(K_t, math.log(s_init)), np.zeros(m), 9)
        if rc <= 0.0035:
            self.s0 = math.exp(float(np.median(ut_c))); self.u_prior = np.full(n, math.log(self.s0))
            self.u[:], self.v[:] = self.u_prior.copy(), 0.0; self.locked = self.mips_fixed = True; self.used_beta = False
            return True
        extra_p = [make_p(k) for k in range(m) if k not in set(scr_vms)]
        if K_t > 1:
            anc = [j for j in range(m) if vm_ram[j] == max_ram][:2]
            for r_lim in lower_rams:
                for ka in anc: extra_p.append(make_p(ka, r_lim))
            for e in range(2): extra_p.append(([elig_lists[i][(i + e * 7) % len(elig_lists[i])] for i in range(n)], pr))
        if evaluate.remaining < len(extra_p) + 15: return False
        obs = obs_s + [self._pack_obs(a, pi, r.fitness) for (a, pi), r in zip(extra_p, evaluate(extra_p)) if r.feasible and r.fitness is not None]
        if len(obs) < m: return False
        ut_c, _, rc = solve_tiny(obs, False, ut_c, np.zeros(m), 8)
        ut_j, v_j, rj = solve_tiny(obs, True, ut_c, np.zeros(m), 16)
        self.locked = True
        if rc > 0.007 and rj < rc * 0.55 and float(np.std(v_j)) > 0.025:
            self.used_beta = True; self.mips_fixed = (rj < (0.0025 if K_t == 1 else 0.0028))
            self.v = v_j.copy() if self.mips_fixed else np.clip(v_j, math.log(0.65), math.log(1.55))
            vm = float(np.mean(self.v)); self.v -= vm; self.s0 = math.exp(float(np.median(ut_j)) + vm)
        else:
            self.used_beta, self.mips_fixed = False, True; self.v[:] = 0.0; self.s0 = math.exp(float(np.median(ut_c)))
        self.u_prior = np.full(n, math.log(self.s0)); self.u[:] = self.u_prior.copy()
        return True

    def _lm(self, obs_list, u0, v0, fit_b, iters, stop_t, ym, damp=0.024, toff=0, act_idx=None, ru_ov=None, u_in0=0.0):
        T, n, m = len(obs_list), self.n, self.m; is_act = act_idx is not None
        if is_act:
            act_idx = np.asarray(act_idx, np.int64); k_u = len(act_idx)
            in_m = np.ones(n, bool); in_m[act_idx] = False; has_in = bool(np.any(in_m))
            dim = k_u + (1 if has_in else 0); fit_b = False; x = np.empty(dim); x[:k_u] = u0[act_idx]
            if has_in: x[-1] = float(u_in0)
            ru, sub, v = (ru_ov or 4e-5) * ym * ym, (obs_list if T <= 180 else obs_list[::max(1, T // 64)]), v0.copy()
        else:
            k_u = n; dim = n + (m if fit_b else 0); u, v = u0.copy(), v0.copy()
            over = T >= int(1.30 * n)
            ru = (3.0e-5 if over else (6.0e-4 if T >= int(1.05 * n) else 1.4e-3)) * ym * ym
            rv, sub = 1.3e-3 * ym * ym, obs_list[::max(1, T // 36)]
        J, res = np.empty((T, dim)), np.empty(T)
        ulo, uhi, vlo, vhi = math.log(0.05), math.log(15.0), math.log(0.65), math.log(1.55)
        rmse, prev_rmse, stall, diag_u, diag_v = math.inf, math.inf, 0, None, None
        for it in range(iters):
            if clock() >= stop_t: break
            if is_act: u = np.full(n, x[-1] if has_in else 0.0); u[act_idx] = x[:k_u]
            a, b, tau = np.exp(u), np.exp(v), max(2.2, 16.0 * (0.60 ** (it + toff)))
            for t, o in enumerate(obs_list):
                Fh, gu, gv = self._eval_grad(a, b, o, tau, True, fit_b)
                if is_act:
                    J[t, :k_u] = gu[act_idx]
                    if has_in: J[t, -1] = float(np.sum(gu[in_m]))
                else:
                    J[t, :n] = gu
                    if fit_b: J[t, n:] = gv
                res[t] = o[14] - Fh
            rmse = float(np.sqrt(np.mean(res * res)))
            if rmse < 0.0004 * ym or (it >= 3 and prev_rmse < math.inf and (prev_rmse - rmse) < 0.003 * prev_rmse and stall >= 1):
                diag_u = np.sum(J[:, :k_u] ** 2, axis=0)
                if fit_b: diag_v = np.sum(J[:, n:] ** 2, axis=0)
                break
            stall = stall + 1 if (it >= 3 and prev_rmse < math.inf and (prev_rmse - rmse) < 0.003 * prev_rmse) else 0
            prev_rmse = rmse
            pd = np.full(dim, ru); td = np.empty(dim)
            if is_act:
                td[:] = x - float(np.median(x[:k_u]))
                if has_in: td[-1] = x[-1] - float(u_in0)
            else:
                td[:n] = (u - float(np.median(u))) if over else (u - self.u_prior)
                if fit_b: pd[n:], td[n:] = rv, v
            if T < dim: diag = np.sum(J * J, axis=0); b_rhs = J.T @ res - pd * td
            else: JTJ, JTr = J.T @ J, J.T @ res; diag = np.diag(JTJ).copy(); rhs = JTr - pd * td
            diag_u = diag[:k_u].copy()
            if fit_b: diag_v = diag[n:].copy()
            sr0 = self._rmse(u, v, sub); accepted = False
            for _ in range(3):
                if clock() >= stop_t: break
                try:
                    if T < dim:
                        inv_d = 1.0 / (damp * diag + pd); Jd = J * inv_d
                        step = b_rhs * inv_d - Jd.T @ np.linalg.solve(np.eye(T) + Jd @ J.T, Jd @ b_rhs)
                    else: step = np.linalg.solve(JTJ + np.diag(damp * diag + pd), rhs)
                except np.linalg.LinAlgError: damp = min(8.0, damp * 4.0); continue
                step[:k_u] = np.clip(step[:k_u], -1.0 if is_act else -1.2, 1.0 if is_act else 1.2)
                if fit_b: step[n:] = np.clip(step[n:], -0.35, 0.35)
                elif is_act and has_in: step[-1] = float(np.clip(step[-1], -1.0, 1.0))
                blr, bsr, b_state = 0.0, sr0, None
                for lr in (1.0, 0.55, 0.25):
                    if is_act:
                        xn = np.clip(x + lr * step, ulo, uhi); un = np.full(n, xn[-1] if has_in else 0.0); un[act_idx] = xn[:k_u]; vn = v
                    else:
                        un = np.clip(u + lr * step[:n], ulo, uhi)
                        if fit_b:
                            vn = np.clip(v + lr * step[n:], vlo, vhi); vm = float(np.mean(vn)); vn -= vm; un = np.clip(un + vm, ulo, uhi)
                        else: vn = v
                    sr = self._rmse(un, vn, sub)
                    if sr < bsr:
                        bsr, blr, b_state = sr, lr, (xn if is_act else (un, vn))
                        if lr == 1.0 and sr < sr0 * 0.88: break
                if blr > 0.0:
                    if is_act: x = b_state
                    else: u, v = b_state
                    accepted = True
                    if blr >= 0.5: damp = max(1e-4, damp * 0.58)
                    break
                damp = min(8.0, damp * 4.0)
                if damp >= 8.0: break
            if not accepted and damp >= 8.0: break
        if is_act:
            u = np.full(n, x[-1] if has_in else 0.0); u[act_idx] = x[:k_u]; sig = np.full(n, 0.26)
            sig[act_idx] = np.clip(1.25 / np.sqrt(np.maximum(diag_u, 0.0) / max(rmse, 0.0006 * ym) ** 2 + 1.0 / 0.09), 0.015, 0.14) if diag_u is not None else 0.05
            self.u, self.sig_vec, self.val_rmse, self.rel_val = u.copy(), sig, rmse, rmse / ym
            return u, (float(x[-1]) if has_in else float(u_in0)), rmse / ym, sig
        if fit_b and diag_v is not None:
            cr = self.rate * self.inv_mips
            for c_val in np.unique(np.round(cr, 7)):
                mask = np.abs(cr - c_val) < 1e-7
                if not np.any(mask): continue
                t_med = float(np.median(diag_v[mask]))
                if t_med <= 1e-12: continue
                thr = 0.015 * t_med; weak = mask & (diag_v < thr)
                if np.any(weak): v = np.where(weak, v * (diag_v / thr), v)
            vm = float(np.mean(v)); v -= vm; u = np.clip(u + vm, ulo, uhi)
        if diag_u is not None: self._diag_u = diag_u
        return u, v, rmse

    def fit(self, stop_t, max_iters=11, max_obs=None, allow_beta=True):
        if len(self.hist) < 20: return self.L_est * np.exp(self.u), self.mips_nom / np.exp(self.v)
        obs = self.hist if (max_obs is None or len(self.hist) <= max_obs) else self.hist[-max_obs:]
        ym = max(0.20, float(np.median([o[14] for o in obs]))); is_over = len(obs) >= self.n
        if not self.init or (is_over and not self.over_init):
            sub = obs[::max(1, len(obs) // 48)]; bv = np.exp(self.v)
            f0 = [self._eval_grad(np.ones(self.n), bv, o, 15.0, False)[0] for o in sub]
            self.s0 = float(np.clip(np.median([o[14] for o in sub]) / max(np.median(f0), 1e-6), 0.12, 4.0))
            self.u_prior = np.full(self.n, math.log(self.s0)); self.u[:] = self.u_prior.copy()
            if not self.locked: self.v[:] = 0.0
            self.init = True; self.over_init = self.over_init or is_over; self.warm_fit = False
        nv = min(28, max(10, len(obs) // 20)); tr_o, va_o = obs[:-nv], obs[-nv:]
        self.val_s0_rel = self._rmse(self.u_prior, self.v, va_o) / ym
        do_b = (not self.mips_fixed) and allow_beta and len(tr_o) >= int(0.95 * (self.n + self.m))
        d0, to0 = (0.010, 2) if self.warm_fit else (0.024, 0)
        u_tr, v_tr, _ = self._lm(tr_o, self.u, self.v, do_b, max_iters, clock() + max(0.2, stop_t - clock()) * 0.74, ym, d0, to0)
        vr = self._rmse(u_tr, v_tr, va_o)
        if is_over and clock() < stop_t - 0.10: u_tr, v_tr, _ = self._lm(obs, u_tr, v_tr, do_b, 3, stop_t, ym, 0.006, 6)
        self.u, self.v, self.warm_fit = u_tr, v_tr, True
        if math.isfinite(vr): self.val_rmse, self.rel_val = vr, vr / ym
        if self._diag_u is not None:
            rs = np.clip(1.35 / np.sqrt(np.maximum(self._diag_u, 0.0) / max(self.val_rmse, 0.0006 * ym) ** 2 + 1.0 / 0.1225), 0.012, 0.32)
            self.sig_vec = np.minimum(rs, 0.09) if (is_over and self.rel_val < 0.012) else rs
        return self.L_est * np.exp(self.u), self.mips_nom / np.exp(self.v)


def alns_search(mdl: FastModel, stop_t: float, rng, init_qs=None, t0_fac=0.005, do_vnd=True):
    """Compact O(1) 3-Phase SA (L2 Breaker + 2-for-1 + 3-Cycle) + Atomic LNS + 4-Pass VND."""
    t0 = clock(); dur = max(0.04, stop_t - t0); n, m, dl, L = mdl.n, mdl.m, mdl.dl, mdl.L
    bisect_l = bisect.bisect_left; elig, esets, tiers, t_tier = mdl.eligible, mdl.elig_sets, mdl.tiers, mdl.t_tier
    exp_c, cheap_c, fast_c = mdl.exp_c, mdl.cheap_c, mdl.fast_c
    qs = construct(mdl, 'mct') if init_qs is None else [list(q) for q in init_qs]
    stats = [mdl.vm_stats(j, qs[j]) for j in range(m)]
    sc, sl, stard, slate, sresp = (sum(s[k] for s in stats) for k in (1, 2, 3, 4, 5))
    l2_scale, w_l2, inv_T = mdl.wM / (m * max(mdl.Mn, 1.0)), 0.0, 0.0

    def try2(j, sj, k, sk):
        oj, ok = stats[j], stats[k]; bm, bh, bl = _base_ex(top, j, k)
        return mdl.obj(max(sj[0], sk[0], bm), sc - oj[1] - ok[1] + sj[1] + sk[1], max(sj[2], sk[2], bh), min(sj[2], sk[2], bl),
                       sl - oj[2] - ok[2] + sj[2] + sk[2], stard - oj[3] - ok[3] + sj[3] + sk[3],
                       slate - oj[4] - ok[4] + sj[4] + sk[4], sresp - oj[5] - ok[5] + sj[5] + sk[5])

    def apply2(j, qj, sj, k, qk, sk, nf):
        nonlocal sc, sl, stard, slate, sresp, top, cur_f, best_f, best_qs
        oj, ok = stats[j], stats[k]; qs[j], qs[k], stats[j], stats[k] = qj, qk, sj, sk
        sc += sj[1] + sk[1] - oj[1] - ok[1]; sl += sj[2] + sk[2] - oj[2] - ok[2]
        stard += sj[3] + sk[3] - oj[3] - ok[3]; slate += sj[4] + sk[4] - oj[4] - ok[4]; sresp += sj[5] + sk[5] - oj[5] - ok[5]
        top, cur_f = _extrema(stats, m), nf
        if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]

    def accept2(j, qj, sj, k, qk, sk):
        nf = try2(j, sj, k, sk)
        df = (nf - cur_f) + (w_l2 * (sj[0] ** 2 + sk[0] ** 2 - stats[j][0] ** 2 - stats[k][0] ** 2) if w_l2 > 0.0 else 0.0)
        if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
            apply2(j, qj, sj, k, qk, sk, nf)

    def scdf(cdf):
        p = bisect_l(cdf, rng.random() * cdf[-1]); return p if p < len(cdf) else len(cdf) - 1

    top = _extrema(stats, m); cur_f = mdl.obj(top[0][0], sc, top[6][0], top[3][0], sl, stard, slate, sresp)
    best_qs, best_f = [list(q) for q in qs], cur_f; f_ref = max(0.20, cur_f)
    T0, T1 = max(0.0008, min(0.012, t0_fac * f_ref)), max(2e-6, 1.0e-5 * f_ref); log_r = math.log(T1 / T0)
    sa_end = t0 + dur * (0.84 if do_vnd else 1.0); sa_dur = max(0.02, sa_end - t0); steps = 0; reverted = False

    while clock() < sa_end:
        prog = (clock() - t0) / sa_dur
        if prog < 0.78: T, w_l2 = T0 * math.exp(log_r * (prog / 0.78)), 0.14 * max(0.0, 1.0 - prog / 0.72) * l2_scale
        elif prog < 0.90: T, w_l2 = (T0 * 0.14) * math.exp(math.log(T1 / (T0 * 0.14)) * ((prog - 0.78) / 0.12)), 0.0
        else:
            T = w_l2 = 0.0
            if not reverted and cur_f > best_f:
                reverted = True; qs = [list(q) for q in best_qs]; stats = [mdl.vm_stats(j, qs[j]) for j in range(m)]
                sc, sl, stard, slate, sresp = (sum(s[k] for s in stats) for k in (1, 2, 3, 4, 5)); top, cur_f = _extrema(stats, m), best_f
        late_c = mdl.find_late(qs, stats)

        # Atomic LNS (ruin 3-6 correlated tasks -> greedy recreate)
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
            tt = _extrema(stats, m)
            for i in sorted(rem_list, key=lambda ii: (dl[ii] if dl else 0.0, -L[ii])):
                el = elig[i]
                cv = el if len(el) <= 12 else (({tt[3][1], tt[4][1]} | {scdf(cheap_c) for _ in range(4)} | {scdf(fast_c) for _ in range(4)}) & esets[i]) or el[:10]
                bj, bf, bq = -1, 1e300, None
                for v in cv:
                    qv = insert_edd(qs[v], i, dl); sv = mdl.vm_stats(v, qv); ov = stats[v]; bm, bh, bl = _base_ex(tt, v)
                    nf = mdl.obj(max(sv[0], bm), t_sc - ov[1] + sv[1], max(sv[2], bh), min(sv[2], bl), t_sl - ov[2] + sv[2],
                                 t_td - ov[3] + sv[3], t_lt - ov[4] + sv[4], t_rp - ov[5] + sv[5])
                    if nf < bf: bf, bj, bq = nf, v, qv
                if bj not in saved: saved[bj] = (list(qs[bj]), stats[bj])
                ov = stats[bj]; bq, bs = mdl.order_vm(bj, bq); qs[bj], stats[bj] = bq, bs
                t_sc += bs[1] - ov[1]; t_sl += bs[2] - ov[2]; t_td += bs[3] - ov[3]; t_lt += bs[4] - ov[4]; t_rp += bs[5] - ov[5]; tt = _extrema(stats, m)
            nf = mdl.obj(tt[0][0], t_sc, tt[6][0], tt[3][0], t_sl, t_td, t_lt, t_rp); df = nf - cur_f
            if df <= 0.0 or (T > 0.0 and df < 18.0 * T and rng.random() < math.exp(-df / T)):
                sc, sl, stard, slate, sresp, top, cur_f = t_sc, t_sl, t_td, t_lt, t_rp, tt, nf
                if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]
            else:
                for j, (oq, os) in saved.items(): qs[j], stats[j] = oq, os

        inv_T = (1.0 / T) if T > 0.0 else 0.0
        for _ in range(300):
            steps += 1; r = rng.random(); mh = ((steps & 7) == 0)
            if late_c and r < 0.28:
                j, idx, i = rng.choice(late_c)
                if idx >= len(qs[j]) or qs[j][idx] != i: continue
                el, _, fc = tiers[t_tier[i]]
                if len(el) <= 1: continue
                k = el[scdf(fc)]
                if k == j: continue
                if rng.random() < 0.45 or not qs[k]:
                    qj, sj = mdl.order_vm(j, qs[j][:idx] + qs[j][idx + 1:]); qk, sk = mdl.order_vm(k, insert_edd(qs[k], i, dl))
                else:
                    qkc = qs[k]; y = min((rng.randrange(len(qkc)) for _ in range(4)), key=lambda yy: abs(L[qkc[yy]] - L[i])); i2 = qkc[y]
                    if j not in esets[i2]: continue
                    qj, sj = mdl.order_vm(j, insert_edd(qs[j][:idx] + qs[j][idx + 1:], i2, dl)); qk, sk = mdl.order_vm(k, insert_edd(qkc[:y] + qkc[y + 1:], i, dl))
                accept2(j, qj, sj, k, qk, sk)
            elif r < 0.56:
                rr = rng.random(); j = top[0][1] if rr < 0.42 else (scdf(exp_c) if rr < 0.72 else rng.randrange(m))
                if not qs[j]: continue
                idx = rng.randrange(len(qs[j])); i = qs[j][idx]; el, cc, _ = tiers[t_tier[i]]
                if len(el) <= 1: continue
                rr2 = rng.random()
                k = el[scdf(cc)] if rr2 < 0.42 else (((top[3][1] if top[3][1] != j else top[4][1]) if len(el) == m else min(el, key=lambda v: stats[v][2] if v != j else 1e300)) if rr2 < 0.78 else rng.choice(el))
                if k == j or k < 0: continue
                qj, qk = qs[j][:idx] + qs[j][idx + 1:], insert_edd(qs[k], i, dl)
                qj, sj = mdl.order_vm(j, qj) if mh else (qj, mdl.vm_stats(j, qj))
                qk, sk = mdl.order_vm(k, qk) if mh else (qk, mdl.vm_stats(k, qk))
                accept2(j, qj, sj, k, qk, sk)
            elif r < 0.80:
                rs = rng.random()
                if rs < 0.35: j, k = scdf(exp_c), scdf(cheap_c)
                elif rs < 0.72:
                    j = top[0][1] if rng.random() < 0.65 else top[1][1]
                    k = top[3][1] if (top[3][1] != j and rng.random() < 0.55) else (top[4][1] if (top[4][1] != j and rng.random() < 0.5) else rng.randrange(m))
                else: j, k = rng.randrange(m), rng.randrange(m)
                if j < 0 or k < 0 or j == k or not qs[j] or not qs[k]: continue
                x, y = rng.randrange(len(qs[j])), rng.randrange(len(qs[k])); i1, i2 = qs[j][x], qs[k][y]
                if k not in esets[i1] or j not in esets[i2]: continue
                qj, qk = insert_edd(qs[j][:x] + qs[j][x + 1:], i2, dl), insert_edd(qs[k][:y] + qs[k][y + 1:], i1, dl)
                qj, sj = mdl.order_vm(j, qj) if mh else (qj, mdl.vm_stats(j, qj))
                qk, sk = mdl.order_vm(k, qk) if mh else (qk, mdl.vm_stats(k, qk))
                accept2(j, qj, sj, k, qk, sk)
            elif r < 0.90:
                # 2-for-1 Bin-Packing Swap
                j = top[0][1] if rng.random() < 0.55 else scdf(exp_c)
                k = top[3][1] if (top[3][1] != j and rng.random() < 0.45) else scdf(cheap_c)
                if j < 0 or k < 0 or j == k or not qs[j] or len(qs[k]) < 2: continue
                qjc, qkc = qs[j], qs[k]; x = max((rng.randrange(len(qjc)) for _ in range(3)), key=lambda xx: L[qjc[xx]]); i1 = qjc[x]
                if k not in esets[i1]: continue
                nk, by1, by2, bdiff = len(qkc), -1, -1, 1e300
                for _ in range(4):
                    y1, y2 = rng.randrange(nk), rng.randrange(nk)
                    if y1 == y2 or j not in esets[qkc[y1]] or j not in esets[qkc[y2]]: continue
                    d = abs(L[qkc[y1]] + L[qkc[y2]] - L[i1])
                    if d < bdiff: bdiff, by1, by2 = d, y1, y2
                if by1 < 0: continue
                lo_y, hi_y = (by1, by2) if by1 < by2 else (by2, by1)
                qj = insert_edd(insert_edd(qjc[:x] + qjc[x + 1:], qkc[by1], dl), qkc[by2], dl)
                qk = insert_edd(qkc[:lo_y] + qkc[lo_y + 1:hi_y] + qkc[hi_y + 1:], i1, dl)
                qj, sj = mdl.order_vm(j, qj) if mh else (qj, mdl.vm_stats(j, qj))
                qk, sk = mdl.order_vm(k, qk) if mh else (qk, mdl.vm_stats(k, qk))
                accept2(j, qj, sj, k, qk, sk)
            elif r < 0.95 and m >= 3:
                # 3-VM Cyclic Ejection Shift
                j = top[0][1] if rng.random() < 0.5 else scdf(exp_c)
                if not qs[j]: continue
                x1 = rng.randrange(len(qs[j])); i1 = qs[j][x1]
                if len(elig[i1]) < 2: continue
                k = rng.choice(elig[i1])
                if k == j or not qs[k]: continue
                x2 = rng.randrange(len(qs[k])); i2 = qs[k][x2]
                if len(elig[i2]) < 2: continue
                l = rng.choice(elig[i2])
                if l == j or l == k or not qs[l]: continue
                x3 = rng.randrange(len(qs[l])); i3 = qs[l][x3]
                if j not in esets[i3]: continue
                qj, qk, ql = insert_edd(qs[j][:x1] + qs[j][x1 + 1:], i3, dl), insert_edd(qs[k][:x2] + qs[k][x2 + 1:], i1, dl), insert_edd(qs[l][:x3] + qs[l][x3 + 1:], i2, dl)
                sj, sk, sl_v = mdl.vm_stats(j, qj), mdl.vm_stats(k, qk), mdl.vm_stats(l, ql)
                oj, ok, ol = stats[j], stats[k], stats[l]
                M, mx, mn = max(sj[0], sk[0], sl_v[0]), max(sj[2], sk[2], sl_v[2]), min(sj[2], sk[2], sl_v[2])
                for v in range(m):
                    if v == j or v == k or v == l: continue
                    sv = stats[v]
                    if sv[0] > M: M = sv[0]
                    if sv[2] > mx: mx = sv[2]
                    if sv[2] < mn: mn = sv[2]
                nf = mdl.obj(M, sc - oj[1] - ok[1] - ol[1] + sj[1] + sk[1] + sl_v[1], mx, mn, sl - oj[2] - ok[2] - ol[2] + sj[2] + sk[2] + sl_v[2],
                             stard - oj[3] - ok[3] - ol[3] + sj[3] + sk[3] + sl_v[3], slate - oj[4] - ok[4] - ol[4] + sj[4] + sk[4] + sl_v[4],
                             sresp - oj[5] - ok[5] - ol[5] + sj[5] + sk[5] + sl_v[5])
                df = nf - cur_f
                if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
                    qs[j], qs[k], qs[l], stats[j], stats[k], stats[l] = qj, qk, ql, sj, sk, sl_v
                    sc += sj[1] + sk[1] + sl_v[1] - oj[1] - ok[1] - ol[1]; sl += sj[2] + sk[2] + sl_v[2] - oj[2] - ok[2] - ol[2]
                    stard += sj[3] + sk[3] + sl_v[3] - oj[3] - ok[3] - ol[3]; slate += sj[4] + sk[4] + sl_v[4] - oj[4] - ok[4] - ol[4]
                    sresp += sj[5] + sk[5] + sl_v[5] - oj[5] - ok[5] - ol[5]; top, cur_f = _extrema(stats, m), nf
                    if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]
            else:
                j = top[0][1] if (rng.random() < 0.35 and top[0][1] >= 0) else rng.randrange(m); qj = qs[j]
                if len(qj) < 2: continue
                x, y = rng.randrange(len(qj)), rng.randrange(len(qj))
                if x == y: continue
                qn = list(qj)
                if rng.random() < 0.5: qn.insert(y, qn.pop(x))
                else: qn[x], qn[y] = qn[y], qn[x]
                sn, oj = mdl.vm_stats(j, qn), stats[j]; bm, bh, bl = _base_ex(top, j)
                nf = mdl.obj(max(sn[0], bm), sc - oj[1] + sn[1], max(sn[2], bh), min(sn[2], bl), sl - oj[2] + sn[2],
                             stard - oj[3] + sn[3], slate - oj[4] + sn[4], sresp - oj[5] + sn[5])
                df = (nf - cur_f) + (w_l2 * (sn[0] ** 2 - oj[0] ** 2) if w_l2 > 0.0 else 0.0)
                if df <= 0.0 or (inv_T > 0.0 and df * inv_T < 18.0 and rng.random() < math.exp(-df * inv_T)):
                    qs[j], stats[j] = qn, sn; sc += sn[1] - oj[1]; sl += sn[2] - oj[2]; stard += sn[3] - oj[3]; slate += sn[4] - oj[4]; sresp += sn[5] - oj[5]
                    top, cur_f = _extrema(stats, m), nf
                    if nf < best_f: best_f, best_qs = nf, [list(q) for q in qs]

    if not do_vnd: return best_qs, best_f
    qs = [list(q) for q in best_qs]; stats = [mdl.vm_stats(j, qs[j]) for j in range(m)]
    sc, sl, stard, slate, sresp = (sum(s[k] for s in stats) for k in (1, 2, 3, 4, 5))
    top = _extrema(stats, m); cur_f = mdl.obj(top[0][0], sc, top[6][0], top[3][0], sl, stard, slate, sresp)
    vnd_end = max(stop_t, clock() + 0.08)

    def vnd_task(j, i, cand_k, swap_mode):
        if clock() >= vnd_end or i not in qs[j]: return False
        idx = qs[j].index(i); qj_rem = qs[j][:idx] + qs[j][idx + 1:]
        qj_r, sj_r = mdl.order_vm(j, qj_rem) if (swap_mode == 0 or stats[j][4] > 0.01) else (qj_rem, mdl.vm_stats(j, qj_rem))
        bf, bmv, Li = cur_f - 1e-10, None, L[i]
        for ci, k in enumerate(cand_k):
            if k == j: continue
            qk_n = insert_edd(qs[k], i, dl)
            qk_n, sk_n = mdl.order_vm(k, qk_n) if dl is not None else (qk_n, mdl.vm_stats(k, qk_n))
            nf = try2(j, sj_r, k, sk_n)
            if nf < bf: bf, bmv = nf, (qj_r, sj_r, k, qk_n, sk_n)
            qkc = qs[k]
            if qkc and (swap_mode == 0 or ci < 4):
                if swap_mode == 0: ys = sorted(range(len(qkc)), key=lambda y: abs(L[qkc[y]] - Li))[:4]
                else:
                    ys = [y for y in range(len(qkc)) if L[qkc[y]] < Li * (0.78 if swap_mode == 2 else 0.85) and j in esets[qkc[y]]]
                    ys.sort(key=lambda y: (L[qkc[y]] if swap_mode == 2 else -L[qkc[y]])); ys = ys[:3]
                for y in ys:
                    i2 = qkc[y]
                    if j not in esets[i2]: continue
                    qj_s, qk_s = insert_edd(qj_rem, i2, dl), insert_edd(qkc[:y] + qkc[y + 1:], i, dl)
                    qj_s, sj_s = mdl.order_vm(j, qj_s) if dl is not None else (qj_s, mdl.vm_stats(j, qj_s))
                    qk_s, sk_s = mdl.order_vm(k, qk_s) if dl is not None else (qk_s, mdl.vm_stats(k, qk_s))
                    nf = try2(j, sj_s, k, sk_s)
                    if nf < bf: bf, bmv = nf, (qj_s, sj_s, k, qk_s, sk_s)
        if bmv is not None: apply2(j, bmv[0], bmv[1], bmv[2], bmv[3], bmv[4], bf); return True
        return False

    for _ in range(3):
        if clock() >= vnd_end: break
        imp = False
        if dl is not None:
            for j in range(m):
                if stats[j][4] <= 0.005: continue
                qm, sm = mdl.order_vm(j, qs[j])
                if qm != qs[j]:
                    oj = stats[j]; bm, bh, bl = _base_ex(top, j)
                    nf = mdl.obj(max(sm[0], bm), sc - oj[1] + sm[1], max(sm[2], bh), min(sm[2], bl), sl - oj[2] + sm[2],
                                 stard - oj[3] + sm[3], slate - oj[4] + sm[4], sresp - oj[5] + sm[5])
                    if nf < cur_f - 1e-10:
                        qs[j], stats[j] = qm, sm; sc += sm[1] - oj[1]; sl += sm[2] - oj[2]; stard += sm[3] - oj[3]; slate += sm[4] - oj[4]; sresp += sm[5] - oj[5]
                        top, cur_f, imp = _extrema(stats, m), nf, True
            for j, _, i in mdl.find_late(qs, stats): imp = vnd_task(j, i, elig[i], 0) or imp
        for j in [v for v in range(m) if stats[v][0] >= top[0][0] * 0.98][:4]:
            for i in list(qs[j]): imp = vnd_task(j, i, sorted((v for v in elig[i] if v != j), key=lambda v: stats[v][0])[:10], 1) or imp
        for j in sorted(range(m), key=lambda v: mdl.cost_rate[v], reverse=True)[:3]:
            for i in list(qs[j]): imp = vnd_task(j, i, sorted((v for v in elig[i] if v != j and mdl.cost_rate[v] < mdl.cost_rate[j]), key=lambda v: (mdl.cost_rate[v], stats[v][0]))[:8], 2) or imp
        if not imp: break
    return [list(q) for q in qs], cur_f


def fast_oracle_polish(p, mdl, best_qs, best_f, evaluate, rng, stop_t, max_fe=None, sla_focus=False, sla_sig=None, sw_pol=0.0, max_f_cap=None):
    """Fast Incremental True-Oracle Batch Polish (O(|q_j|) patching + 2-for-1 + Direct Pareto)."""
    n, m, dl, L, elig, esets = p.n, p.m, mdl.dl, mdl.L, mdl.eligible, mdl.elig_sets
    sig_p = (0.50 if sla_sig is None else float(sla_sig)) if sla_focus else 0.0
    sw_p = float(sw_pol) if sw_pol > 0.0 else 0.24; f_cap = best_f if max_f_cap is None else float(max_f_cap)
    mdl.set_mode(sig_p, 1.0)
    cur_st = [mdl.vm_stats(j, best_qs[j]) for j in range(m)]
    sc, sl, stard, slate, sresp = (sum(s[k] for s in cur_st) for k in (1, 2, 3, 4, 5))
    top = _extrema(cur_st, m); mmk, mcr = top[0][0] + 1e-9, max(mdl.cost_rate) + 1e-9
    v_out = [1.0 + 3.0 * (cur_st[j][0] / mmk) + 1.5 * (mdl.cost_rate[j] / mcr) + 4.0 * cur_st[j][4] for j in range(m)]
    v_in = [1.0 + 3.0 * (1.0 - cur_st[j][0] / mmk) + 2.0 * (1.0 - mdl.cost_rate[j] / mcr) for j in range(m)]
    fw, lp, fe0 = [x * x for x in mdl.mips], (0.52 if sla_focus else 0.24), evaluate.used
    base_a, base_pr = queues_to_sol(best_qs, n)

    def _sla_pen(M, c_, td_, lt_):
        s_ = (td_ / n / mdl.Mn + lt_ / n) if dl is not None else 0.0
        p_ = (max(0.0, M - mdl.D) / mdl.D if mdl.D else 0.0) + (max(0.0, c_ - mdl.Cmax) / mdl.Cmax if mdl.Cmax else 0.0)
        return s_ + mdl.base_lam * p_

    cur_sla = _sla_pen(top[0][0], sc, stard, slate) if sla_focus else 0.0
    cur_sf = mdl.obj(top[0][0], sc, top[6][0], top[3][0], sl, stard, slate, sresp)

    def resync():
        nonlocal cur_st, sc, sl, stard, slate, sresp, top, cur_sla, cur_sf, base_a, base_pr
        mdl.set_mode(sig_p, 1.0); cur_st = [mdl.vm_stats(j, best_qs[j]) for j in range(m)]
        sc, sl, stard, slate, sresp = (sum(s[k] for s in cur_st) for k in (1, 2, 3, 4, 5)); top = _extrema(cur_st, m)
        cur_sla = _sla_pen(top[0][0], sc, stard, slate) if sla_focus else 0.0
        cur_sf = mdl.obj(top[0][0], sc, top[6][0], top[3][0], sl, stard, slate, sresp)
        base_a, base_pr = queues_to_sol(best_qs, n)

    def patch_sol(ch):
        a, pr = base_a[:], base_pr[:]
        for v, qv in ch.items():
            for pos, i in enumerate(qv): a[i], pr[i] = v, pos
        return a, pr

    def surr_score(ch):
        c_, l_, td_, lt_, rp_ = sc, sl, stard, slate, sresp
        vms = tuple(ch.keys()); bm, bh, bl = _base_ex(top, vms[0], vms[1] if len(vms) > 1 else -1)
        M, mx, mn = bm, bh, bl
        for v, qv in ch.items():
            ns, os = mdl.vm_stats(v, qv), cur_st[v]
            if ns[0] > M: M = ns[0]
            if ns[2] > mx: mx = ns[2]
            if ns[2] < mn: mn = ns[2]
            c_ += ns[1] - os[1]; l_ += ns[2] - os[2]; td_ += ns[3] - os[3]; lt_ += ns[4] - os[4]; rp_ += ns[5] - os[5]
        f = mdl.obj(M, c_, mx, mn, l_, td_, lt_, rp_)
        nsla = _sla_pen(M, c_, td_, lt_) if sla_focus else 0.0
        return (f + ((0.12 * sw_p) if best_f > f_cap else sw_p) * nsla) if sla_focus else f, nsla, f

    while evaluate.remaining > 0 and clock() < stop_t:
        rem = evaluate.remaining if max_fe is None else min(evaluate.remaining, max_fe - (evaluate.used - fe0))
        bsz = min(rem, 80 if rem > 800 else (48 if rem > 256 else (24 if rem > 48 else rem)))
        if bsz <= 0: break
        late = mdl.find_late(best_qs, cur_st); lp_cur = (0.12 if best_f > f_cap else lp) if sla_focus else lp
        pool_sz = (int(bsz * 1.6) if bsz >= 64 else bsz * 2) if (clock() < stop_t - 0.15 and m <= 64) else bsz
        pool, seen, att = [], set(), 0
        while len(pool) < pool_sz and att < pool_sz * 5:
            att += 1; r = rng.random()
            if (late and r < lp_cur) or r < 0.50:
                is_late = bool(late and r < lp_cur)
                if is_late:
                    j, x, i = rng.choice(late); ws = fw
                    if x >= len(best_qs[j]) or best_qs[j][x] != i: continue
                else:
                    j = rng.choices(range(m), weights=v_out)[0]; ws = v_in
                    if not best_qs[j]: continue
                    x = rng.randrange(len(best_qs[j])); i = best_qs[j][x]
                ws_e = [ws[v] if v != j else 0.0 for v in elig[i]]
                if len(elig[i]) <= 1 or sum(ws_e) <= 0.0: continue
                k = rng.choices(elig[i], weights=ws_e)[0]; mk = ('r', i, j, k)
                if k == j or mk in seen: continue
                seen.add(mk); qj, qk = best_qs[j][:x] + best_qs[j][x + 1:], insert_edd(best_qs[k], i, dl)
                if is_late: qj, qk = mdl.order_vm(j, qj)[0], mdl.order_vm(k, qk)[0]
                ch = {j: qj, k: qk}
            elif r < 0.80:
                j = rng.choices(range(m), weights=v_out)[0]
                if not best_qs[j]: continue
                x = rng.randrange(len(best_qs[j])); i1 = best_qs[j][x]
                ws_e = [v_in[v] if (v != j and best_qs[v]) else 0.0 for v in elig[i1]]
                if sum(ws_e) <= 0.0: continue
                k = rng.choices(elig[i1], weights=ws_e)[0]
                if k == j or not best_qs[k]: continue
                qkc = best_qs[k]
                y = min((rng.randrange(len(qkc)) for _ in range(4)), key=lambda yy: abs(L[qkc[yy]] - L[i1])) if (rng.random() < 0.65 and len(qkc) > 1) else rng.randrange(len(qkc))
                i2 = qkc[y]; mk = ('s', min(i1, i2), max(i1, i2))
                if j not in esets[i2] or mk in seen: continue
                seen.add(mk); ch = {j: insert_edd(best_qs[j][:x] + best_qs[j][x + 1:], i2, dl), k: insert_edd(qkc[:y] + qkc[y + 1:], i1, dl)}
            elif r < 0.92:
                j = rng.choices(range(m), weights=v_out)[0]
                if not best_qs[j]: continue
                qjc = best_qs[j]; x = max((rng.randrange(len(qjc)) for _ in range(3)), key=lambda xx: L[qjc[xx]]); i1 = qjc[x]
                ws_e = [v_in[v] if (v != j and len(best_qs[v]) >= 2) else 0.0 for v in elig[i1]]
                if sum(ws_e) <= 0.0: continue
                k = rng.choices(elig[i1], weights=ws_e)[0]; qkc = best_qs[k]; nk = len(qkc)
                if k == j or nk < 2: continue
                by1 = by2 = -1; bdiff = 1e300
                for _ in range(4):
                    y1, y2 = rng.randrange(nk), rng.randrange(nk)
                    if y1 == y2 or j not in esets[qkc[y1]] or j not in esets[qkc[y2]]: continue
                    d = abs(L[qkc[y1]] + L[qkc[y2]] - L[i1])
                    if d < bdiff: bdiff, by1, by2 = d, y1, y2
                if by1 < 0: continue
                ia, ib = qkc[by1], qkc[by2]; mk = ('2s', i1, min(ia, ib), max(ia, ib))
                if mk in seen: continue
                seen.add(mk); lo_y, hi_y = (by1, by2) if by1 < by2 else (by2, by1)
                ch = {j: insert_edd(insert_edd(qjc[:x] + qjc[x + 1:], ia, dl), ib, dl), k: insert_edd(qkc[:lo_y] + qkc[lo_y + 1:hi_y] + qkc[hi_y + 1:], i1, dl)}
            else:
                j = rng.choices(range(m), weights=v_out)[0]; qj = best_qs[j]
                if len(qj) < 2: continue
                x, y = rng.randrange(len(qj)), rng.randrange(len(qj)); mk = ('o', j, x, y)
                if x == y or mk in seen: continue
                seen.add(mk); qa = list(qj); qa.insert(y, qa.pop(x)); ch = {j: qa}
            sc_v, ns_v, sf_v = surr_score(ch); pool.append((sc_v, ns_v, sf_v, (mk, tuple(ch.keys()), ch)))
        if not pool: break
        pool.sort(key=lambda x: x[0]); n_top = max(1, int(bsz * 0.80)); chosen = pool[:n_top]
        if len(pool) > n_top and len(chosen) < bsz: chosen.extend(rng.sample(pool[n_top:], min(bsz - len(chosen), len(pool) - n_top)))
        moves = [(mv, ns_v, sf_v) for _, ns_v, sf_v, mv in chosen]; imp = []; cur_P = best_f + sw_p * cur_sla
        for (mv, ns, sf_v), res in zip(moves, evaluate([patch_sol(mv[2]) for mv, _, _ in moves])):
            if not res.feasible or res.fitness is None: continue
            rf, vms = res.fitness, mv[1]; df = best_f - rf
            if sla_focus:
                nP = rf + sw_p * ns
                if best_f > f_cap:
                    if df > 0.0 and (ns <= cur_sla + 0.004 or nP < cur_P - 1e-6): imp.append((df + sw_p * (cur_sla - ns), mv, rf, ns))
                elif rf <= f_cap and nP < cur_P - 1e-6 and (df >= 0.0 or (ns < cur_sla - 0.0004 and sf_v <= cur_sf + (rf - best_f) + 0.0025)):
                    imp.append((cur_P - nP, mv, rf, ns)); v_out[vms[0]] = min(50.0, v_out[vms[0]] * 1.40 + 0.8)
                    if len(vms) == 2: v_in[vms[1]] = min(50.0, v_in[vms[1]] * 1.40 + 0.8)
            elif df > 0.0:
                imp.append((df, mv, rf, ns)); v_out[vms[0]] = min(50.0, v_out[vms[0]] * 1.45 + 1.0)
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
                rm = evaluate([patch_sol(merged)])[0]
                if rm.feasible and rm.fitness is not None:
                    ok_m = (rm.fitness < bsf)
                    if sla_focus:
                        _, ms, msf = surr_score(merged); mP, bP = rm.fitness + sw_p * ms, bsf + sw_p * bsla
                        ok_m = (best_f > f_cap and rm.fitness < bsf and (ms <= bsla + 0.003 or mP < bP - 1e-6)) or (
                            rm.fitness <= f_cap and mP < bP - 1e-6 and (rm.fitness <= best_f or (ms < cur_sla - 0.0004 and msf <= cur_sf + (rm.fitness - best_f) + 0.0025)))
                    if ok_m:
                        for v, qv in merged.items(): best_qs[v] = qv
                        best_f = rm.fitness; resync(); continue
            for v, qv in bmv[2].items(): best_qs[v] = qv
            best_f = bsf; resync()
    mdl.set_mode(mdl.default_sig, 1.0)
    return best_qs, best_f


def solve(p, evaluate, rng):
    start_clock(p); stop, n, m, budget = 0.88 * p.cpu_limit_s, p.n, p.m, p.budget
    r_search = random.Random(rng.randrange(1 << 30))
    mdl, ident = FastModel(p, sigma=0.35), SystemID(p)

    # Wave 0 (2 FE)
    q_bfs0 = construct(mdl, 'bfs')
    q0, _ = alns_search(mdl, min(stop * 0.04, clock() + 0.30), r_search, construct(mdl, 'mct'), t0_fac=0.006, do_vnd=False)
    init_c = [q0, q_bfs0][:evaluate.remaining]; init_r = evaluate([queues_to_sol(q, n) for q in init_c])
    bi = min(range(len(init_r)), key=lambda x: init_r[x].fitness if init_r[x].feasible else math.inf)
    best_qs, best_f = [list(q) for q in init_c[bi]], init_r[bi].fitness
    archive = [(r.fitness, mdl.expected_sla(q), [list(x) for x in q]) for q, r in zip(init_c, init_r) if r.feasible and r.fitness is not None]

    # Stage 0: 2-Stage Fast Direct MIPS ID (8 FE Clean screen -> Cross-Tier Anchors if noisy)
    if ident.direct_mips_id(p, evaluate, min(stop * 0.16, clock() + 3.5)):
        mdl.set_params(ident.L_est * ident.s0, ident.mips_nom / np.exp(ident.v), 0.25, 1.0)

    cr_now = list(mdl.cost_rate); by_cr = sorted(range(m), key=lambda j: (cr_now[j], j))
    mid_v = max(1, m // 2); low_vms, high_vms = by_cr[:mid_v], by_cr[mid_v:]
    c_tiers, e_tiers, lo_el, hi_el = [], [], [], []
    for i in range(n):
        el = sorted(mdl.eligible[i], key=lambda j: (cr_now[j], j))
        cmin, cmax = cr_now[el[0]], cr_now[el[-1]]; min_t = min(len(el), max(2, len(el) // 16))
        ct = [j for j in el if cr_now[j] <= cmin * 1.05]; et = [j for j in el if cr_now[j] >= cmax * 0.95]
        c_tiers.append(ct if len(ct) >= 2 else el[:min_t]); e_tiers.append(et if len(et) >= 2 else el[-min_t:])
        h = max(1, len(el) // 2); lo_el.append(el[:h]); hi_el.append(el[h:] if len(el) > h else el)
    probe_pr = [-d for d in p.deadline] if p.deadline is not None else list(range(n))
    probe_idx = ext_idx = mid_idx = 0

    def run_probes(k, pure_L=False):
        nonlocal probe_idx, ext_idx, mid_idx
        k = min(k, evaluate.remaining)
        if k <= 0: return
        pure_mode = pure_L or ident.mips_fixed; noisy_free = ident.locked and ident.used_beta and not ident.mips_fixed; probes = []
        for _ in range(k):
            t = probe_idx; probe_idx += 1
            is_mid = (ident.K_t > 1 and (t % 20) in (3, 10, 17)) if pure_mode else (((t & 1) == 1) if noisy_free else ((t % 3) == 1))
            if not is_mid:
                rot = ext_idx; ext_idx += 1
                a = [c_tiers[i][(rot % len(c_tiers[i]) + rng.randrange(min(2, len(c_tiers[i])))) % len(c_tiers[i])] if rng.random() < 0.5 else e_tiers[i][rot % len(e_tiers[i])] for i in range(n)]
            else:
                rot = mid_idx; mid_idx += 1
                v1, v2, vh = low_vms[rot % len(low_vms)], low_vms[(rot + 1) % len(low_vms)], high_vms[rot % len(high_vms)]; a = []
                for i in range(n):
                    es = mdl.elig_sets[i]
                    if rng.random() < 0.5: a.append((v1 if rng.random() < 0.5 else v2) if (v1 in es and v2 in es) else (v1 if v1 in es else (v2 if v2 in es else lo_el[i][rot % len(lo_el[i])])))
                    else: a.append(vh if vh in es else hi_el[i][rot % len(hi_el[i])])
            probes.append((a, probe_pr))
        for (a, pi), r in zip(probes, evaluate(probes)):
            if r.feasible and r.fitness is not None: ident.add_obs(a, pi, r.fitness)

    def fit_upd(t_b, iters, max_obs=None, allow_b=True):
        Lh, mh = ident.fit(min(stop * 0.82, clock() + t_b), iters, max_obs, allow_b)
        if not math.isfinite(ident.rel_val): return
        if ident.rel_val > 0.14 or (len(ident.hist) < n and ident.rel_val > ident.val_s0_rel * 0.92):
            mdl.set_params(ident.L_est * np.exp(ident.u_prior), ident.mips_nom / np.exp(ident.v), 0.25, 1.0)
        else: mdl.set_params(Lh, mh, ident.sig_vec, 1.0)

    def submit(cands):
        nonlocal best_qs, best_f
        cands = [q for q in cands if q is not None][:evaluate.remaining]
        if not cands: return
        for q, r in zip(cands, evaluate([queues_to_sol(q, n) for q in cands])):
            if r.feasible and r.fitness is not None:
                archive.append((r.fitness, mdl.expected_sla(q), [list(x) for x in q]))
                if r.fitness < best_f: best_f, best_qs = r.fitness, [list(x) for x in q]

    def run_wave(tot_t, warm=False):
        cands, lm = [], (2.0 if (mdl.D or mdl.Cmax) else 1.0)
        if not warm:
            mdl.set_mode(mdl.default_sig, 1.0, lm); q_a, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.48), r_search, construct(mdl, 'mct'), t0_fac=0.0055)
            mdl.set_mode(0.0, 1.0, lm); q_s, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.18), r_search, q_a, t0_fac=0.0018)
            mdl.set_mode(mdl.default_sig, 2.4, lm); q_b, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.34), r_search, construct(mdl, 'bfs'), t0_fac=0.0045)
            cands.extend([q_a, q_s, q_b])
        else:
            mdl.set_mode(1.0, 1.0, lm); q_mct = construct(mdl, 'mct')
            use_f = (mdl.eval_qs(q_mct) < mdl.eval_qs(best_qs) * 1.015) or (ident.used_beta and mdl.eval_qs(q_mct) < mdl.eval_qs(best_qs) * 1.05)
            seed_qs, t0_w = (q_mct, 0.0050) if use_f else (best_qs, 0.0025)
            if mdl.expected_sla(seed_qs) < 0.008:
                mdl.set_mode(mdl.default_sig, 1.0, lm); q1, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.55), r_search, seed_qs, t0_fac=t0_w)
                mdl.set_mode(0.0, 1.0, lm); q2, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.45), r_search, q1, t0_fac=0.0015)
                cands.extend([q1, q2])
            else:
                sm_rub = 1.0 + 0.32 / max(mdl.base_wSl * n, 0.05)
                # Track 1: Pure + Joint Cost-MCT + Rubric + Sharp
                mdl.set_mode(1.0, 1.0, lm); q_pure, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.27), r_search, seed_qs, t0_fac=t0_w)
                q_cm, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.14), r_search, construct(mdl, 'cmct'), t0_fac=0.0045)
                mdl.set_mode(0.5, sm_rub, lm); q_pr, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.12), r_search, q_pure, t0_fac=0.0022)
                mdl.set_mode(0.0, 1.0, lm); q_sh, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.11), r_search, q_pure, t0_fac=0.0016)
                # Track 2: EDD-MCT Homotopy Low-SLA Basin
                mdl.set_mode(0.5, 10.0, lm); q_e10, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.13), r_search, construct(mdl, 'edd'), t0_fac=0.0052)
                mdl.set_mode(0.5, max(3.2, sm_rub * 1.50), lm); q_e4, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.12), r_search, q_e10, t0_fac=0.0026)
                mdl.set_mode(0.5, sm_rub, lm); q_er, _ = alns_search(mdl, min(stop, clock() + tot_t * 0.11), r_search, q_e4, t0_fac=0.0022)
                cands.extend([q_pure, q_cm, q_pr, q_sh, q_e10, q_e4, q_er])
        submit(cands)

    cp10, cp25, cp50 = math.ceil(0.10 * budget), math.ceil(0.25 * budget), math.ceil(0.50 * budget)
    if cp10 >= int(1.45 * (n + m)):
        c1 = int(1.60 * (n + m)) if n < 700 else int(1.40 * (n + m))
        run_probes(min(c1, cp10 - evaluate.used - 10))
        fit_upd(min(stop * 0.28, 10.5 if n >= 700 else 7.8), 12, c1, True)
        run_wave(min(stop * 0.19, 6.8), False)
        fe_l10 = min(32, cp10 - evaluate.used)
        if fe_l10 > 0 and clock() < stop * 0.55:
            best_qs, best_f = fast_oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, min(stop * 0.55, clock() + 0.50), fe_l10, False)
            archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))
        noisy_free = ident.used_beta and not ident.mips_fixed
        c2 = int(2.60 * (n + m)) if n < 700 else int((1.90 if noisy_free else 2.30) * (n + m))
        run_probes(min(max(0, c2 - len(ident.hist)), cp25 - evaluate.used - 6))
        fit_upd(min(stop * (0.28 if noisy_free else 0.20), (11.0 if n >= 700 else 6.8) if noisy_free else (7.5 if n >= 700 else 5.2)), 14 if noisy_free else 10, c2, True)
    else:
        c1, c2 = (int(1.45 * (n + m)), int(1.90 * (n + m))) if n < 700 else (int(1.30 * (n + m)), int(1.55 * (n + m)))
        lm = 2.0 if (mdl.D or mdl.Cmax) else 1.0; use_blk = ident.mips_fixed and n >= 80 and ident.K_t <= 3
        if use_blk:
            order_L = np.argsort(-ident.L_est); fixed_a = [c_tiers[i][i % len(c_tiers[i])] for i in range(n)]
            def run_blk(k, act_set):
                k = min(k, evaluate.remaining)
                if k <= 0: return
                ps = []
                for rot in range(k):
                    a = list(fixed_a)
                    for i in act_set:
                        a[i] = c_tiers[i][(rot % len(c_tiers[i]) + rng.randrange(min(2, len(c_tiers[i])))) % len(c_tiers[i])] if rng.random() < 0.5 else e_tiers[i][rot % len(e_tiers[i])]
                    ps.append((a, probe_pr))
                for (a, pi), r in zip(ps, evaluate(ps)):
                    if r.feasible and r.fitness is not None: ident.add_obs(a, pi, r.fitness)
            pol10 = min(10, max(6, int(0.04 * cp10))); n1 = max(0, cp10 - evaluate.used - pol10 - 4)
            K1 = min(n, max(20, int(0.74 * n1))); act1 = order_L[:K1]; run_blk(n1, set(act1.tolist()))
            ym1 = max(0.20, float(np.median([o[14] for o in ident.hist])))
            u1, u_in1, r1, sig1 = ident._lm(ident.hist, ident.u_prior, ident.v, False, 14, min(stop * 0.25, clock() + (3.6 if n >= 700 else 2.6)), ym1, 0.02, 0, act1, 5e-5, math.log(ident.s0))
            mdl.set_params(ident.L_est * np.exp(u1), ident.mips_nom / np.exp(ident.v), sig1, 1.0)
        else:
            pol10 = min(10, max(6, int(0.04 * cp10))); run_probes(max(0, cp10 - evaluate.used - pol10 - 4), pure_L=True)
            fit_upd(min(stop * 0.14, 3.8 if n >= 700 else 2.8), 9, None, False); r1 = 1.0
        tw1 = min(stop * 0.13, 2.5); qm1 = construct(mdl, 'mct')
        mdl.set_mode(1.0, 1.2, lm); qr, _ = alns_search(mdl, min(stop, clock() + tw1 * 0.58), r_search, qm1, t0_fac=0.0052)
        mdl.set_mode(0.0, 1.0, lm); qs1, _ = alns_search(mdl, min(stop, clock() + tw1 * 0.42), r_search, qr, t0_fac=0.0022)
        submit([qm1, qr, qs1])
        fe_l10 = cp10 - evaluate.used
        if fe_l10 > 0 and clock() < stop * 0.40:
            best_qs, best_f = fast_oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, min(stop * 0.40, clock() + 0.50), fe_l10, False)
            archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))
        avail25 = max(0, cp25 - evaluate.used - 4); pol25 = min(14, max(6, int(0.04 * (cp25 - cp10)))) if avail25 > 16 else 0
        n2 = max(0, avail25 - pol25)
        if use_blk and r1 <= 0.018:
            K2 = min(n - K1, max(20, int(0.74 * n2))); act2 = order_L[K1:K1 + K2]; run_blk(n2, set(act2.tolist())); act12 = order_L[:K1 + K2]
            ym2 = max(0.20, float(np.median([o[14] for o in ident.hist])))
            u2, _, _, sig2 = ident._lm(ident.hist, u1, ident.v, False, 14, min(stop * 0.52, clock() + (7.5 if n >= 700 else 4.8)), ym2, 0.02, 0, act12, 3e-5, u_in1)
            mdl.set_params(ident.L_est * np.exp(u2), ident.mips_nom / np.exp(ident.v), sig2, 1.0)
            ident.u = u2.copy(); ident.init = ident.over_init = True; ident.warm_fit = False
        else:
            if use_blk: ident.init = ident.over_init = ident.warm_fit = False
            run_probes(n2); fit_upd(min(stop * 0.24, 8.8 if n >= 700 else 5.2), 12, c1, True)
        tw2 = min(stop * 0.15, 3.4); qm2 = construct(mdl, 'mct')
        mdl.set_mode(1.0, 1.0, lm); qa2, _ = alns_search(mdl, min(stop, clock() + tw2 * 0.45), r_search, qm2, t0_fac=0.0050)
        mdl.set_mode(0.0, 1.0, lm); qb2, _ = alns_search(mdl, min(stop, clock() + tw2 * 0.30), r_search, qa2, t0_fac=0.0020)
        mdl.set_mode(0.5, 2.2, lm); qc2, _ = alns_search(mdl, min(stop, clock() + tw2 * 0.25), r_search, construct(mdl, 'edd'), t0_fac=0.0042)
        submit([qm2, qa2, qb2, qc2])
        fe_l25 = cp25 - evaluate.used
        if fe_l25 > 0 and clock() < stop * 0.66:
            best_qs, best_f = fast_oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, min(stop * 0.66, clock() + 0.60), fe_l25, False)
            archive.append((best_f, mdl.expected_sla(best_qs), [list(x) for x in best_qs]))
        run_probes(max(0, min(c2 - len(ident.hist), cp50 - evaluate.used - 6)))
        fit_upd(min(stop * 0.20, 7.6 if n >= 700 else 4.6), 12, c2, True)
        if use_blk and ident.rel_val > 0.012 and clock() < stop * 0.68:
            ident.u = ident.u_prior.copy(); ident.warm_fit = False; fit_upd(min(stop * 0.14, 4.5), 10, c2, True)

    if ident.used_beta and not ident.mips_fixed and ident.rel_val > 0.0035 and clock() < stop * 0.66:
        fit_upd(min(stop * 0.14, 4.5), 6, len(ident.hist), True)

    sf = (0.56 if evaluate.remaining > 1500 else 0.70) if ident.rel_val < 0.008 else (0.58 if ident.rel_val < 0.025 else 0.42)
    run_wave(max(0.5, stop - clock()) * sf, True)

    sla_sig = 0.50 if ident.rel_val < 0.02 else 0.85; rt, rfe = max(0.0, stop - clock()), evaluate.remaining
    do_pareto = (mdl.dl is not None and ident.rel_val < 0.05 and rt > 0.50 and rfe > 40)
    if do_pareto: best_qs, best_f = fast_oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, clock() + rt * 0.50, int(rfe * 0.50), False)
    else: best_qs, best_f = fast_oracle_polish(p, mdl, best_qs, best_f, evaluate, r_search, stop, None, False)
    archive.append((best_f, mdl.expected_sla(best_qs, sla_sig), [list(x) for x in best_qs]))

    archive = [(rf, mdl.expected_sla(q, sla_sig), q) for rf, _, q in archive]
    sw = 0.24 if ident.rel_val < 0.02 else (0.16 if ident.rel_val < 0.05 else 0.10)
    mr = 1.010 if ident.rel_val < 0.02 else (1.005 if ident.rel_val < 0.05 else 1.003)
    f_cap = best_f * mr
    if do_pareto and clock() < stop - 0.15 and evaluate.remaining > 12:
        bs_base = mdl.expected_sla(best_qs, sla_sig); sw_seed = sw * 1.45
        p_seed = (best_f, bs_base, best_qs); b_sc = best_f + sw_seed * bs_base
        for rf, rs, q in archive:
            if rf <= best_f * 1.028 and (rf <= f_cap or rs < bs_base * 0.80):
                sc_c = rf + sw_seed * rs
                if sc_c < b_sc - 1e-6: b_sc, p_seed = sc_c, (rf, rs, q)
        c_qs, c_f = fast_oracle_polish(p, mdl, [list(x) for x in p_seed[2]], p_seed[0], evaluate, r_search, stop, None, True, sla_sig, sw, f_cap)
        archive.append((c_f, mdl.expected_sla(c_qs, sla_sig), [list(x) for x in c_qs]))
        if c_f < best_f: best_f, best_qs = c_f, c_qs; f_cap = best_f * mr

    final_qs, bpx = best_qs, best_f + sw * mdl.expected_sla(best_qs, sla_sig)
    for rf, rs, q in archive:
        if rf <= f_cap and rf + sw * rs < bpx - 1e-6: bpx, final_qs = rf + sw * rs, q

    print(json.dumps({'method': 'soka_alns_v3', 'FE': evaluate.used, 'obs': len(ident.hist),
                      'rel_val': round(ident.rel_val, 4), 'used_beta': ident.used_beta, 'mips_fixed': ident.mips_fixed,
                      'best_f': best_f, 'cpu_s': round(time.process_time(), 2)}), file=sys.stderr, flush=True)
    return queues_to_sol(final_qs, n)


if __name__ == '__main__':
    run(solve)
