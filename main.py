import json, math, os, statistics


def active(t, v):
    y = [math.log10(x) for x in v]
    s = sorted(y)
    best = None
    for j in range(len(s) - 1):
        g = s[j + 1] - s[j]
        if g >= 0.15 and j + 1 >= 2 and len(s) - j - 1 >= 10 and (s[j] <= -0.7 or g >= 0.35):
            if best is None or g > best[0]:
                best = (g, s[j], s[j + 1])
    if best:
        th = (best[1] + best[2]) / 2
        return [(a, b) for a, b in zip(t, y) if b > th]
    return list(zip(t, y))


def deglitch(p):
    drop = set()
    for i in range(len(p)):
        nb = []
        if i > 0:
            nb.append(p[i - 1][1])
        if i < len(p) - 1:
            nb.append(p[i + 1][1])
        if len(nb) == 2 and abs(nb[0] - nb[1]) < 0.2 and abs(p[i][1] - sum(nb) / 2) > 0.4:
            drop.add(i)
    return [p[i] for i in range(len(p)) if i not in drop]


def classify(t, v):
    a = active(t, v)
    if len(a) < 15 or a[-1][0] - a[0][0] < 14:
        return "insufficient_data", None
    c = deglitch(a)
    n = len(c)
    if n < 15:
        return "insufficient_data", None
    tt = [p[0] for p in c]
    yy = [p[1] for p in c]
    py = [0.0]
    py2 = [0.0]
    for y in yy:
        py.append(py[-1] + y)
        py2.append(py2[-1] + y * y)

    def sse(i, j):
        m = j - i
        s = py[j] - py[i]
        return (py2[j] - py2[i]) - s * s / m if m else 0.0

    s0 = sse(0, n)
    # best single step (up only)
    bs = None
    for k in range(6, n - 6):
        e = sse(0, k) + sse(k, n)
        if bs is None or e < bs[0]:
            bs = (e, k)
    se, sk = bs
    shift = (py[n] - py[sk]) / (n - sk) - py[sk] / sk
    # best hinge: flat then linear rise
    pt = [0.0]
    pt2 = [0.0]
    pyt = [0.0]
    for x, y in zip(tt, yy):
        pt.append(pt[-1] + x)
        pt2.append(pt2[-1] + x * x)
        pyt.append(pyt[-1] + x * y)
    bh = None
    for k in range(6, n - 6):
        t0 = tt[k]
        m = n - k
        sx = (pt[n] - pt[k]) - m * t0
        sxx = (pt2[n] - pt2[k]) - 2 * t0 * (pt[n] - pt[k]) + m * t0 * t0
        sxy = (pyt[n] - pyt[k]) - t0 * (py[n] - py[k])
        sy = py[n]
        den = n * sxx - sx * sx
        if den <= 0:
            continue
        sl = (n * sxy - sx * sy) / den
        a0 = (sy - sl * sx) / n
        e = py2[n] - a0 * sy - sl * sxy
        if bh is None or e < bh[0]:
            bh = (e, k, sl, a0)
    he, hk, hsl, ha0 = bh
    rise = hsl * (tt[-1] - tt[hk])

    def refine_onset(anchor, base):
        # Model-based onset for a confirmed rise: flat at base, then
        # sl*u + c*u^2 (u = t - t0). The crossing/step anchor is biased
        # late for slow or accelerating rises; grid-search t0 and adopt
        # it only on a clear fit win, a rising candidate segment (an
        # operating-level plateau before onset must not pull t0 early),
        # and the confirmation gate.
        # refit base from pre-window points only: the caller's base
        # (median up to the hinge knot) already contains early rise
        pre_win = [y for x, y in zip(tt, yy) if x < anchor - 30.0]
        if len(pre_win) >= 3:
            base = statistics.median(pre_win)
        sdy2 = sum((y - base) ** 2 for y in yy)

        def fits(t0):
            # candidate rises from fixed base, kept as separate models:
            # linear sl*u, quadratic c*u^2, two-segment linear with the
            # breakpoint at the anchor (where the rise became clear).
            # A joint sl+c fit would make t0 unidentifiable.
            k = anchor - t0
            su2 = su4 = suy = su2y = 0.0
            s11 = s12 = s22 = s1y = s2y = 0.0
            for x, y in zip(tt, yy):
                if x <= t0:
                    continue
                u = x - t0
                u2 = u * u
                dy = y - base
                su2 += u2
                su4 += u2 * u2
                suy += u * dy
                su2y += u2 * dy
                w1 = u if u < k else k
                w2 = u - k if u > k else 0.0
                s11 += w1 * w1
                s12 += w1 * w2
                s22 += w2 * w2
                s1y += w1 * dy
                s2y += w2 * dy
            out = []
            if su2 > 0:
                sl = suy / su2
                out.append((sdy2 - sl * suy, "lin", sl, 0.0))
            if su4 > 0:
                c = su2y / su4
                out.append((sdy2 - c * su2y, "quad", 0.0, c))
            den = s11 * s22 - s12 * s12
            if den > 0 and k >= 3:
                sl1 = (s1y * s22 - s2y * s12) / den
                sl2 = (s11 * s2y - s12 * s1y) / den
                # sl1 ~ 0 makes t0 unidentifiable (a step in disguise)
                if sl2 > 0 and sl1 >= 0.3 * sl2:
                    out.append((sdy2 - sl1 * s1y - sl2 * s2y, "two", sl1, sl2))
            return out

        fa = fits(anchor)
        if not fa:
            return anchor
        ea = [f[0] for f in fa if f[1] == "lin"][0]
        lo = max(tt[0], anchor - 30.0)
        # best linear/quadratic candidate and best two-segment candidate
        # by fit; the two-segment model (one extra parameter) must win
        # clearly, else its flexibility drags t0 late on curved rises
        best_lq = None
        best_two = None

        def scan(t0):
            nonlocal best_lq, best_two
            for f in fits(t0):
                cand = (f[0], t0, f[1], f[2], f[3])
                if f[1] == "two":
                    if best_two is None or f[0] < best_two[0]:
                        best_two = cand
                elif best_lq is None or f[0] < best_lq[0]:
                    best_lq = cand

        t0 = lo
        while t0 < anchor:
            scan(t0)
            t0 += 1.0
        if best_lq is None:
            return anchor
        for cand in (best_lq, best_two):
            if cand is None:
                continue
            t0 = max(lo, cand[1] - 1.0)
            while t0 <= min(anchor, cand[1] + 1.0):
                scan(t0)
                t0 += 0.25
        # compare fits over the region from the earlier candidate onset:
        # whole-series SSE dilutes the improvement with shared noise,
        # and a shared region keeps the three models comparable
        def reg_sse(kd, q1, q2, s0, r0):
            tot = 0.0
            for x, y in zip(tt, yy):
                if x < r0:
                    continue
                if x <= s0:
                    pred = base
                elif kd == "lin":
                    pred = base + q1 * (x - s0)
                elif kd == "quad":
                    pred = base + q2 * (x - s0) ** 2
                else:
                    k = anchor - s0
                    pred = base + q1 * min(x - s0, k) + q2 * max(0.0, x - s0 - k)
                tot += (y - pred) ** 2
            return tot

        r0 = best_lq[1]
        if best_two is not None:
            r0 = min(r0, best_two[1])
        wl = reg_sse(best_lq[2], best_lq[3], best_lq[4], best_lq[1], r0)
        if best_two is not None:
            wt = reg_sse(best_two[2], best_two[3], best_two[4], best_two[1], r0)
        else:
            wt = None
        # the two-segment model has an extra parameter and can drag
        # t0 far too early on a plain linear rise (its best t0 sat
        # 17 days before the linear candidate's on a synthetic
        # linear case), so it must win the region by 10% to lead;
        # either candidate may still serve if the leader is
        # rejected by the guards
        ea_reg = reg_sse("lin", [f[2] for f in fa if f[1] == "lin"][0], 0.0, anchor, r0)
        order = [(wl, best_lq)]
        if wt is not None:
            order.append((wt, best_two))
            if wt <= 0.90 * wl:
                order.reverse()
        for w_cand, cand in order:
            e, t0, kind, p1, p2 = cand
            if t0 >= anchor:
                continue
            if w_cand > 0.90 * ea_reg:
                # a small region win still counts when the candidate
                # clearly beats a flat line inside its own segment
                seg_pts = [(x, y) for x, y in zip(tt, yy) if t0 <= x <= anchor]
                seg_flat = sum((y - base) ** 2 for x, y in seg_pts)
                seg_mod = 0.0
                for x, y in seg_pts:
                    if kind == "lin":
                        pred = base + p1 * (x - t0)
                    elif kind == "quad":
                        pred = base + p2 * (x - t0) ** 2
                    else:
                        k = anchor - t0
                        pred = base + p1 * min(x - t0, k) + p2 * max(0.0, x - t0 - k)
                    seg_mod += (y - pred) ** 2
                if not (w_cand <= 0.95 * ea_reg and seg_flat > 0
                        and seg_mod <= 0.70 * seg_flat):
                    continue
            end_slope = {"lin": p1, "quad": 2 * p2 * (tt[-1] - t0),
                         "two": p2}[kind]
            if end_slope <= 0:
                continue
            if guards_pass(t0, kind, p1, p2, anchor, base):
                return t0
        return anchor

    def guards_pass(t0, kind, p1, p2, anchor, base):
        def predict(x):
            if x <= t0:
                return base
            u = x - t0
            if kind == "lin":
                return base + p1 * u
            if kind == "quad":
                return base + p2 * u * u
            k = anchor - t0
            return base + p1 * min(u, k) + p2 * max(0.0, u - k)

        def slope(pts):
            m = len(pts)
            sx = sum(p[0] for p in pts)
            sy = sum(p[1] for p in pts)
            sxx = sum(p[0] * p[0] for p in pts)
            sxy = sum(p[0] * p[1] for p in pts)
            den = m * sxx - sx * sx
            return (m * sxy - sx * sy) / den if den > 0 else 0.0

        seg = [(x, y) for x, y in zip(tt, yy) if t0 <= x <= anchor]
        post = [(x, y) for x, y in zip(tt, yy) if x >= anchor]
        if len(seg) >= 3 and len(post) >= 4:
            ps = slope(post)
            ss = slope(seg)
            # an operating-level plateau has ss/ps ~0.02; a genuine
            # accelerating rise ~0.2, linear ~1.0: 0.10 separates them
            if ps > 0 and ss < 0.10 * ps:
                return False
            # an operating block rises to a plateau then drops back
            # near base before the real rise; a genuine rise never does
            if len(seg) >= 8:
                # window scales with segment size: a fixed 5-point
                # window is pure noise on dense (30000-point) data
                w = max(5, len(seg) // 20)
                roll = [sum(p[1] for p in seg[i:i + w]) / w
                        for i in range(len(seg) - w + 1)]
                run_max = roll[0]
                for m in roll[1:]:
                    if (run_max >= base + 0.08 and m <= run_max - 0.05
                            and m <= base + 0.06):
                        return False
                    run_max = max(run_max, m)
            # an operating block at the segment start is already
            # elevated in its first quarter; a genuine rise is not
            span = seg[-1][0] - seg[0][0]
            if span >= 10:
                fq = [y for x, y in seg if x <= seg[0][0] + 0.25 * span]
                lt = [y for x, y in seg if x >= seg[0][0] + 0.67 * span]
                if len(fq) >= 3 and len(lt) >= 3:
                    fq_elev = sum(fq) / len(fq) - base
                    lt_elev = sum(lt) / len(lt) - base
                    if fq_elev >= 0.06 and fq_elev >= 0.45 * lt_elev:
                        return False
            # the candidate model must beat a flat line inside the
            # candidate segment itself, not only on the whole series,
            # and must not lose clearly to a two-level step inside
            # the segment: an operating-level plateau before the
            # real onset (dev-1) is a step, not a rise, and a step
            # fits it far better than any rise model (segment SSE
            # ratio ~2.8); genuine quad/linear rises fit at least
            # as well as the best step (ratio <= ~0.95)
            seg_model = sum((y - predict(x)) ** 2 for x, y in seg)
            seg_flat = sum((y - base) ** 2 for x, y in seg)
            if seg_model >= 0.90 * seg_flat:
                return False
            if len(seg) >= 8:
                ys = [y for _, y in seg]
                tot = sum(ys)
                tot2 = sum(y * y for y in ys)
                run = 0.0
                run2 = 0.0
                step_best = None
                for i in range(len(ys) - 1):
                    run += ys[i]
                    run2 += ys[i] * ys[i]
                    m1 = i + 1
                    m2 = len(ys) - m1
                    if m1 < 2 or m2 < 2:
                        continue
                    e = (run2 - run * run / m1
                         + (tot2 - run2) - (tot - run) ** 2 / m2)
                    if step_best is None or e < step_best:
                        step_best = e
                # dev-1's plateau scores 2.8-4.9 here; genuine
                # quad/linear segments with noise score <= ~1.9
                if step_best is not None and seg_model > 2.00 * step_best:
                    return False
            # thirds increments: a plateau jumps in the first
            # increment then goes flat (dev-1: +0.079 then +0.017,
            # ratio 0.22); a genuine rise keeps rising into the
            # last third. Real dev noise (sd ~0.018) keeps this
            # ratio well clear of 0.25 for real rises
            if span >= 9:
                t1 = seg[0][0] + span / 3
                t2 = seg[0][0] + 2 * span / 3
                th = [[y for x, y in seg if x <= t1],
                      [y for x, y in seg if t1 < x <= t2],
                      [y for x, y in seg if x > t2]]
                if all(len(g) >= 2 for g in th):
                    e1, e2, e3 = [sum(g) / len(g) - base for g in th]
                    if e3 < 0.04:
                        return False
                    # a too-early t0 leaves the first third already
                    # carrying most of the segment elevation
                    if e1 > 0.5 * e3:
                        return False
                    if (e2 - e1) > 0.01 and (e3 - e2) < 0.25 * (e2 - e1):
                        return False
                    if (e2 - e1) <= 0.01 and (e3 - e2) < 0.01:
                        return False
        pre = [p for p in a if p[0] < t0]
        pst = [p for p in a if p[0] >= t0]
        return (len(pre) >= 6 and len(pst) >= 7
                and pre[-1][0] - pre[0][0] >= 10
                and pst[-1][0] - pst[0][0] >= 14)
    # best spike: up then back down, coarse grid if large
    stride = 1 if n <= 400 else (n + 299) // 300
    cand = list(range(6, n - 4, stride))
    if cand[-1] != n - 5:
        cand.append(n - 5)
    bsp = None
    for ii in range(len(cand)):
        k1 = cand[ii]
        for k2 in cand[ii + 1:]:
            if k2 - k1 < 3 or n - k2 < 5:
                continue
            e = sse(0, k1) + sse(k1, k2) + sse(k2, n)
            if bsp is None or e < bsp[0]:
                bsp = (e, k1, k2)
    # refine spike around coarse best
    if stride > 1 and bsp:
        _, k1, k2 = bsp
        for a1 in range(max(6, k1 - stride), min(n - 9, k1 + stride) + 1):
            for a2 in range(max(a1 + 3, k2 - stride), min(n - 5, k2 + stride) + 1):
                e = sse(0, a1) + sse(a1, a2) + sse(a2, n)
                if e < bsp[0]:
                    bsp = (e, a1, a2)
    label, onset = "no_change", None
    if bsp:
        pe, k1, k2 = bsp
        pre = py[k1] / k1
        mid = (py[k2] - py[k1]) / (k2 - k1)
        rec = (py[n] - py[k2]) / (n - k2)
        elev = mid - pre
        mspan = tt[k2 - 1] - tt[k1]
        gate = ((k2 - k1 >= 4 and mspan >= 1.5 and elev >= 0.20)
                or (k2 - k1 >= 3 and mspan >= 1.2 and elev >= 0.28))
        if (gate
                and abs(rec - pre) <= 0.18 and abs(rec - pre) <= 0.6 * elev
                and pe <= 0.75 * min(se, he)):
            label, onset = "spike_recovery", (tt[k1 - 1] + tt[k1]) / 2
    if label == "no_change" and hsl > 0 and rise >= 0.20 and he < 0.85 * se:
        # rise must keep rising to the end, not just jump
        post = yy[hk:]
        h1 = sum(post[:len(post) // 3]) / max(1, len(post) // 3)
        h2 = sum(post[-len(post) // 3:]) / max(1, len(post) // 3)
        if h2 - h1 >= 0.12:
            label = "sustained_rise"
            # onset: first time rolling median crosses local pre-rise level + 0.07
            med = []
            for i in range(n):
                w = sorted(yy[max(0, i - 2):min(n, i + 3)])
                med.append(w[len(w) // 2])
            base = statistics.median(yy[:hk])
            tot = statistics.median(yy[-10:]) - base
            thr = base + max(0.07, 0.12 * tot)
            onset = tt[hk]
            for i in range(hk, n):
                if med[i] >= thr and (i + 1 >= n or med[i + 1] >= thr - 0.02):
                    onset = tt[i]
                    break
            onset = refine_onset(onset, base)
    if label == "no_change" and shift >= 0.06 and se <= 0.85 * s0:
        label, onset = "step_stable", (tt[sk - 1] + tt[sk]) / 2
        # a step whose post segment keeps rising is a rise
        post = yy[sk:]
        h1 = sum(post[:len(post) // 2]) / max(1, len(post) // 2)
        h2 = sum(post[len(post) // 2:]) / max(1, len(post) - len(post) // 2)
        if h2 - h1 >= 0.20:
            label = "sustained_rise"
            onset = refine_onset(onset, statistics.median(yy[:sk]))
    if label != "no_change":
        pre = [p for p in a if p[0] < onset]
        post = [p for p in a if p[0] >= onset]
        if (len(pre) < 6 or len(post) < 7 or (len(pre) > 1 and pre[-1][0] - pre[0][0] < 10)
                or (len(post) > 1 and post[-1][0] - post[0][0] < 14)):
            return "insufficient_data", None
    return label, (round(onset, 4) if onset is not None else None)


def main():
    inp = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    for f in sorted(os.listdir(inp)):
        if not f.endswith(".in"):
            continue
        with open(os.path.join(inp, f), encoding="utf-8") as fh:
            d = json.load(fh)
        lab, on = classify(d["timestamps"], d["values"])
        with open(os.path.join(out, f[:-3] + ".out"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"label": lab, "onset_time": on}) + "\n")


if __name__ == "__main__":
    main()
