"""Fixed priority-7 controller; appended to the frozen fast QSNS definitions."""
HISTORY_LENGTH = 50


def solve(p, evaluate, rng):
    start_clock(p)
    model = FastModel(p)
    stop = .85 * p.cpu_limit_s
    best = model.state(edd_mct(p))
    r = evaluate([best.solution()])[0]
    if not r.feasible or r.fitness is None:
        raise ValueError('Initializer evaluation invalid')
    best_f = r.fitness
    seen = {best.key()}
    orders = [sorted(range(p.n), key=lambda i: (p.deadline[i] if p.deadline else i, i)),
              sorted(range(p.n), key=lambda i: -p.est_length[i]),
              sorted(range(p.n), key=lambda i: p.est_length[i])]
    for order in orders:
        if evaluate.remaining <= 0 or resource_clock() >= .2 * stop:
            break
        cand = construct(model, order, .2 * stop)
        if cand is None:
            break
        key = cand.key()
        if key in seen:
            continue
        seen.add(key)
        r = evaluate([cand.solution()])[0]
        if r.feasible and r.fitness is not None and r.fitness < best_f:
            best, best_f = cand, r.fitness
    current, current_f = best, best_f
    history = [current_f] * HISTORY_LENGTH
    batches = idle = generated = duplicates = improvements = 0
    accepted_better = accepted_worse = accepted_neutral = 0
    while evaluate.remaining > 0 and resource_clock() < stop:
        pool, keys = [], set()
        for _ in range(16):
            if resource_clock() >= stop:
                break
            cand = fast_perturb(current, rng)
            generated += 1
            key = cand.key()
            if key in seen or key in keys:
                duplicates += 1
                continue
            keys.add(key)
            pool.append(cand)
        if not pool:
            idle += 1
            if idle >= 50:
                break
            continue
        idle = 0
        pool.sort(key=lambda cand: cand.f)
        selected = pool[:3]
        if len(pool) > 3:
            selected.append(rng.choice(pool[3:]))
        selected = selected[:evaluate.remaining]
        for cand in selected:
            seen.add(cand.key())
        candidates = []
        for cand, r in zip(selected, evaluate([cand.solution() for cand in selected])):
            if not r.feasible or r.fitness is None:
                continue
            candidates.append((r.fitness, cand))
            if r.fitness < best_f:
                best, best_f = cand, r.fitness
                improvements += 1
        if candidates:
            value, cand = min(candidates, key=lambda pair: pair[0])
            if value <= current_f or value < history[batches % HISTORY_LENGTH]:
                accepted_better += value < current_f
                accepted_worse += value > current_f
                accepted_neutral += value == current_f
                current, current_f = cand, value
        history[batches % HISTORY_LENGTH] = current_f
        batches += 1
    print(json.dumps({'method': 'QSNS_LateAcceptance', 'mode': 'late_acceptance',
        'history_length': HISTORY_LENGTH, 'FE': evaluate.used, 'best_rounded': best_f,
        'cpu_s': time.process_time(), 'generated': generated, 'duplicates': duplicates,
        'nominal_calls': model.calls, 'batches': batches, 'actual_improvements': improvements,
        'accepted_better': accepted_better, 'accepted_worse': accepted_worse,
        'accepted_neutral': accepted_neutral}), file=sys.stderr, flush=True)
    return best.solution()


if __name__ == '__main__':
    run(solve)
