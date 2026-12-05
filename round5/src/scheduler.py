"""Minimal EDD-MCT + local block wrapper; no QSNS proposal/refinement engine."""
import json

KERNEL='dsb'
BLOCK_BITS=10
KERNEL_STEPS=64
KERNEL_SAMPLES=8


def solve(p, evaluate, rng):
    start_clock(p)
    model = Model(p)
    best = model.state(edd_mct(p))
    first = evaluate([best.solution()])[0]
    best_f = first.fitness
    seen = {best.key()}
    nrng = np.random.default_rng(rng.getrandbits(64))
    stat = dict(blocks=0,generated=0,duplicates=0,repair=0,mapping_cpu_s=0.,kernel_cpu_s=0.,decode_cpu_s=0.,strict_improvements=0)
    stop = .85*p.cpu_limit_s
    while evaluate.remaining>0 and resource_clock()<stop:
        block = Block(best, rng, BLOCK_BITS)
        c, lin, pairs = block.fit()
        stat['mapping_cpu_s'] += block.fit_cpu_s
        if resource_clock()>=stop:break
        J,h,offset = qubo_to_ising(c,lin,pairs)
        before=time.process_time()
        spins=solve_ising(KERNEL,J,h,nrng,steps=KERNEL_STEPS,samples=KERNEL_SAMPLES)
        stat['kernel_cpu_s'] += time.process_time()-before
        if resource_clock()>=stop:break
        before=time.process_time()
        # Decode up to16 lowest-energy states, not all fitted catalogued masks.
        candidates=block.sample_states(spins[:16])
        unique={}
        for cand in candidates:
            key=cand.key();stat['generated']+=1
            if key in seen or key in unique:
                stat['duplicates']+=1;continue
            unique[key]=cand
        pool=sorted(unique.values(),key=lambda x:x.f)
        chosen=pool[:3]
        if len(pool)>3:chosen.append(rng.choice(pool[3:]))
        chosen=chosen[:evaluate.remaining]
        stat['decode_cpu_s']+=time.process_time()-before
        stat['blocks']+=1
        if not chosen:
            if stat['blocks']>=200 and stat['generated']==stat['duplicates']:break
            continue
        if resource_clock()>=stop:break
        for cand in chosen:seen.add(cand.key())
        for cand,res in zip(chosen,evaluate([x.solution() for x in chosen])):
            if res.feasible and res.fitness is not None and res.fitness<best_f:
                best,best_f=cand,res.fitness;stat['strict_improvements']+=1
    print(json.dumps(dict(method=KERNEL,FE=evaluate.used,best_rounded=best_f,initial_rounded=first.fitness,
                          nominal_calls=model.calls,bits=BLOCK_BITS,steps=KERNEL_STEPS,samples=KERNEL_SAMPLES,**stat)),file=sys.stderr,flush=True)
    return best.solution()


if __name__=='__main__':
    run(solve)
