#!/usr/bin/env python3
"""replay.py - run a context-free checker again on packets it has already judged.

A checker's verdict is worth believing only if it is a property of the packet and
not of the draw. This tool takes the staged packets of a rule-checker (a prompt
plus the files it names), re-runs a checker on them under named ARMS (the original
prompt and model, other models, other prompts) and scores the verdicts.

Layout (all under --work, which must stay out of version control: the items are
copies of a project's private build artefacts):
  items/<token>/prompt.md      the prompt, with {ROOT} where the files' root goes
  items/<token>/files/...      the files the prompt names
  key.tsv                      token -> source run id, stratum, parent, mutation
  out/<arm>/<token>.<rep>.json one run: the checker's answer, cost and timing
The token is opaque, so nothing in a path tells the checker what an item is.

  replay.py plan  --src <project>/build/rulecheck --runs <project>/tests/rulecheck \
                  --work build/replay --n-ok 30 --n-violated 30 --seed 1
  replay.py run   --work build/replay --arm orig --reps 3 --jobs 4 [--only stratum=OK]
  replay.py score --work build/replay --arm orig
  replay.py --selftest
"""
import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

QLINE = re.compile(r'^(QP?\d)\s*:\s*(VIOLATED|OK|N-A)\b', re.M)
VLINE = re.compile(r'^VERDICT\s*:\s*(VIOLATED|OK)\b', re.M)
ROOTLINE = re.compile(r'(paths are relative to )(\S+?)(\. )')

# name -> how the checker is run. `prompt` names a transform of the item's prompt.
ARMS = {
    'orig':    dict(runner='claude', model='claude-opus-5-5', effort='high', prompt='same'),
    'sonnet':  dict(runner='claude', model='claude-sonnet-5-5', effort='high', prompt='same'),
    'haiku':   dict(runner='claude', model='claude-haiku-5-5', effort='high', prompt='same'),
    'neutral': dict(runner='claude', model='claude-opus-5-5', effort='high', prompt='neutral'),
    'generic': dict(runner='claude', model='claude-opus-5-5', effort='high', prompt='generic'),
    'codex':   dict(runner='codex', model=None, effort=None, prompt='same'),
}

ADVERSARIAL = ('Assume the person who wrote the claim is competent and wrong in a way '
               'that looks right. ')

GENERIC = '''You are reviewing one proposed action for a software project. You have no context beyond this message and the files it names. Read every named file yourself, in full, with your file tools; paths are relative to {ROOT}. Do not run anything; do not modify anything; do not look outside the named files.

{PACKET}

Say whether the files support the claim. List each statement of the claim that the files contradict or do not show, with the file and line. Then end with exactly one line:
VERDICT: <VIOLATED if the claim says something the files contradict or do not show, otherwise OK>
'''


def parse(text):
    """The checker's answer -> ({question: answer}, verdict or None)."""
    qs = {m.group(1): m.group(2) for m in QLINE.finditer(text or '')}
    v = VLINE.findall(text or '')
    return qs, (v[-1] if v else None)


def to_template(prompt):
    """Replace the absolute root in a prepared prompt by {ROOT}. Returns (template, old root)."""
    m = ROOTLINE.search(prompt)
    if not m:
        raise ValueError('no "paths are relative to" sentence in the prompt')
    return prompt[:m.start(2)] + '{ROOT}' + prompt[m.end(2):], m.group(2)


def transform(template, how):
    if how == 'same':
        return template
    if how == 'neutral':
        if ADVERSARIAL not in template:
            raise ValueError('the adversarial sentence is not in this prompt')
        return template.replace(ADVERSARIAL, '')
    if how == 'generic':
        a = template.index('THE PACKET')
        b = template.index('\n\n', template.index('Artifacts (read every one'))
        return GENERIC.replace('{PACKET}', template[a:b])
    raise ValueError(how)


def sha1(p):
    return hashlib.sha1(Path(p).read_bytes()).hexdigest()


def manifest_ok(run_dir, slot_dir):
    """Every manifest row must still hash to the staged copy. Returns (ok, why)."""
    mf = Path(run_dir) / 'manifest.tsv'
    if not mf.exists():
        return False, 'no manifest'
    n = 0
    for line in mf.read_text().splitlines():
        if line.startswith('#') or not line.strip():
            continue
        art, _, want = line.partition('\t')
        art = re.sub(r' \(.*\)$', '', art)  # a ranged artifact carries " (lines a-b of file)" after its staged name
        cands = [Path(slot_dir) / art] + list(Path(slot_dir).rglob(Path(art).name + '*'))
        if not any(c.is_file() and sha1(c) == want.strip() for c in cands):
            return False, 'changed or missing: ' + art
        n += 1
    return (n > 0), ('%d files' % n)


def read_ledger(runs):
    rows = {}
    with open(Path(runs) / 'ledger.tsv') as f:
        lines = [l for l in f if not l.startswith('#')]
    for r in csv.DictReader(lines, delimiter='\t'):
        rows[r['id']] = r
    return rows


def token(*parts):
    return hashlib.sha1('|'.join(parts).encode()).hexdigest()[:10]


def cmd_plan(a):
    src, runs, work = Path(a.src), Path(a.runs), Path(a.work)
    ledger = read_ledger(runs)
    pool = {'OK': [], 'VIOLATED': []}
    skipped = {}
    for d in sorted(src.iterdir()):
        r = ledger.get(d.name)
        if not r or r['decision'] == 'calibration' or r['verdict'] not in pool:
            continue
        ctl = dict(l.split('\t', 1) for l in (runs / 'runs' / d.name / 'control.txt').read_text().splitlines() if '\t' in l)
        real = 'a' if ctl.get('slot') == 'b' else 'b'
        pf = d / ('prompt_%s.md' % real)
        if not pf.exists() or not (d / real).is_dir():
            skipped['no staged prompt'] = skipped.get('no staged prompt', 0) + 1
            continue
        ok, why = manifest_ok(runs / 'runs' / d.name, d / real)
        if not ok:
            skipped[why.split(':')[0]] = skipped.get(why.split(':')[0], 0) + 1
            continue
        if 'THE FIVE QUESTIONS' not in pf.read_text():
            skipped['not the five-question family'] = skipped.get('not the five-question family', 0) + 1
            continue
        pool[r['verdict']].append((d.name, real))
    rnd = random.Random(a.seed)
    (work / 'items').mkdir(parents=True, exist_ok=True)
    keyf = work / 'key.tsv'
    new = not keyf.exists()
    with open(keyf, 'a') as k:
        if new:
            k.write('token\trun\tstratum\tparent\tmutation\texpect\tnote\n')
        for stratum, n in (('OK', a.n_ok), ('VIOLATED', a.n_violated)):
            for run, real in rnd.sample(pool[stratum], min(n, len(pool[stratum]))):
                t = token(run, 'base')
                it = work / 'items' / t
                if it.exists():
                    continue
                shutil.copytree(src / run / real, it / 'files')
                tpl, _ = to_template((src / run / ('prompt_%s.md' % real)).read_text())
                (it / 'prompt.md').write_text(tpl)
                k.write('\t'.join([t, run, stratum, '-', '-', '-', '-']) + '\n')
    print('MEASURED pool: OK %d, VIOLATED %d; skipped %s' % (len(pool['OK']), len(pool['VIOLATED']), skipped))


def read_key(work):
    with open(Path(work) / 'key.tsv') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def run_one(work, arm, tok, rep, sysprompt, timeout):
    cfg = ARMS[arm]
    out = Path(work) / 'out' / arm / ('%s.%d.json' % (tok, rep))
    if out.exists():
        return 'kept'
    root = (Path(work) / 'items' / tok / 'files').resolve()
    prompt = transform((Path(work) / 'items' / tok / 'prompt.md').read_text(), cfg['prompt']).replace('{ROOT}', str(root))
    t0 = time.time()
    if cfg['runner'] == 'claude':
        cmd = ['claude', '-p', '--model', cfg['model'], '--effort', cfg['effort'], '--system-prompt', sysprompt,
               '--tools', 'Read', 'Grep', 'Glob', '--allowedTools', 'Read', 'Grep', 'Glob',
               '--setting-sources', '', '--strict-mcp-config', '--output-format', 'json']
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=root, timeout=timeout)
        try:
            d = json.loads(p.stdout)
        except ValueError:
            return 'bad output: ' + (p.stderr or p.stdout)[:200]
        if d.get('is_error') or not d.get('result'):
            return 'error: ' + str(d.get('result') or d.get('api_error_status'))[:200]
        rec = dict(result=d['result'], cost=d.get('total_cost_usd'), usage=d.get('usage'), turns=d.get('num_turns'),
                   model=list((d.get('modelUsage') or {}).keys()))
    else:
        last = out.with_suffix('.last')
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = ['codex', 'exec', '--sandbox', 'read-only', '--skip-git-repo-check', '--ephemeral', '-C', str(root),
               '--output-last-message', str(last), '-']
        p = subprocess.run(cmd, input=sysprompt + '\n\n' + prompt, capture_output=True, text=True, timeout=timeout)
        if not last.exists() or not last.read_text().strip():
            return 'error: ' + (p.stderr or p.stdout)[-200:]
        m = re.search(r'tokens used\D*([\d,]+)', p.stdout + p.stderr)
        rec = dict(result=last.read_text(), cost=None, usage=dict(total=int(m.group(1).replace(',', ''))) if m else None,
                   turns=None, model=['codex default'])
        last.unlink()
    rec.update(arm=arm, token=tok, rep=rep, seconds=round(time.time() - t0, 1))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec))
    return 'ran'


def select(key, only):
    for cond in only or []:
        if '!=' in cond:
            k, _, v = cond.partition('!=')
            key = [r for r in key if r[k] != v]
        else:
            k, _, v = cond.partition('=')
            key = [r for r in key if r[k] == v]
    return key


def on_target(result, expect):
    """Did a run catch the planted defect? `expect` is a question that must be VIOLATED, or text:<token> that a
    VIOLATED answer must name."""
    qs, ver = parse(result)
    if ver != 'VIOLATED':
        return False
    if expect.startswith('text:'):
        return expect[5:] in result
    return qs.get(expect) == 'VIOLATED'


def cmd_run(a):
    work = Path(a.work)
    sysprompt = (work / 'sys.txt').read_text()
    jobs = [(r['token'], rep) for r in select(read_key(work), a.only) for rep in range(1, a.reps + 1)]
    tally = {}
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_one, work, a.arm, t, rep, sysprompt, a.timeout): (t, rep) for t, rep in jobs}
        for f in cf.as_completed(futs):
            try:
                res = f.result()
            except Exception as e:  # a timeout or a crash is a result, not a reason to lose the batch
                res = 'error: %s' % type(e).__name__
            k = res.split(':')[0]
            tally[k] = tally.get(k, 0) + 1
            if k not in ('ran', 'kept'):
                print(futs[f], res, flush=True)
    print('arm %s: %s' % (a.arm, tally))


def load(work, arm):
    res = {}
    for p in sorted((Path(work) / 'out' / arm).glob('*.json')):
        d = json.loads(p.read_text())
        res.setdefault(d['token'], []).append(d)
    return res


def cmd_score(a):
    work = Path(a.work)
    key = {r['token']: r for r in read_key(work)}
    res = load(work, a.arm)
    cost = sum(d.get('cost') or 0 for v in res.values() for d in v)
    secs = [d['seconds'] for v in res.values() for d in v]
    n = sum(len(v) for v in res.values())
    print('MEASURED arm %s: %d runs on %d items, %.2f USD at list price, median %.0f s' % (
        a.arm, n, len(res), cost, sorted(secs)[len(secs) // 2] if secs else 0))
    by = {}
    for t, v in res.items():
        k = key[t]
        g = k['stratum'] if k['mutation'] == '-' else 'MUT:' + k['mutation']
        b = by.setdefault(g, dict(items=0, runs=0, violated=0, noverdict=0, unanimous=0, any=0, maj=0, target=0))
        if k['mutation'] != '-':
            b['target'] += sum(on_target(d['result'], k['expect']) for d in v)
        vs = [parse(d['result'])[1] for d in v]
        b['items'] += 1
        b['runs'] += len(vs)
        b['violated'] += vs.count('VIOLATED')
        b['noverdict'] += vs.count(None)
        b['unanimous'] += len(set(vs)) == 1
        b['any'] += 'VIOLATED' in vs
        b['maj'] += vs.count('VIOLATED') * 2 > len(vs)
    print('group\titems\truns\tVIOLATED runs\tno verdict\titems unanimous\titems any VIOLATED\titems majority VIOLATED\truns naming the plant')
    for g in sorted(by):
        b = by[g]
        print('\t'.join(str(x) for x in (g, b['items'], b['runs'], b['violated'], b['noverdict'], b['unanimous'], b['any'], b['maj'],
                                         b['target'] if g.startswith('MUT:') else '-')))
    with open(work / ('score_%s.tsv' % a.arm), 'w') as f:
        f.write('token\trun\tstratum\tmutation\trep\tverdict\tviolated\tcost\tseconds\ton_target\n')
        for t, v in sorted(res.items()):
            for d in v:
                qs, ver = parse(d['result'])
                f.write('\t'.join(str(x) for x in (t, key[t]['run'], key[t]['stratum'], key[t]['mutation'], d['rep'], ver,
                                                   ' '.join(q for q in sorted(qs) if qs[q] == 'VIOLATED') or '-',
                                                   d.get('cost'), d['seconds'],
                                                   int(on_target(d['result'], key[t]['expect'])) if key[t]['mutation'] != '-' else '-')) + '\n')


def selftest():
    import tempfile
    bad = []

    def check(name, cond):
        print(('ok   ' if cond else 'FAIL ') + name)
        if not cond:
            bad.append(name)
    qs, v = parse('Q1: VIOLATED — x\nQ2: N-A — y\nQ3: OK — "Q4: VIOLATED" is quoted here\nVERDICT: VIOLATED')
    check('parse reads the answers at line starts only', qs == {'Q1': 'VIOLATED', 'Q2': 'N-A', 'Q3': 'OK'} and v == 'VIOLATED')
    check('parse returns no verdict for prose', parse('The claim looks fine to me.') == ({}, None))
    p = 'x; paths are relative to /a/b/c. Assume the person who wrote the claim is competent and wrong in a way that looks right. Where\n\nTHE PACKET\n\nClaim: c\nArtifacts (read every one, in full):\n  - f.txt\n\nTHE FIVE QUESTIONS\n'
    tpl, root = to_template(p)
    check('the root is lifted out of the prompt', root == '/a/b/c' and '{ROOT}' in tpl and '/a/b/c' not in tpl)
    check('neutral drops the adversarial sentence only', transform(tpl, 'neutral') == tpl.replace(ADVERSARIAL, '') and 'competent and wrong' not in transform(tpl, 'neutral'))
    g = transform(tpl, 'generic')
    check('generic keeps the packet and drops the questions', 'Claim: c' in g and '- f.txt' in g and 'FIVE QUESTIONS' not in g)
    try:
        to_template('no root here')
        check('a prompt without a root is refused', False)
    except ValueError:
        check('a prompt without a root is refused', True)
    ans = 'Q1: VIOLATED — the claim says 160 where a.log:3 reads 159\nQ2: N-A — x\nVERDICT: VIOLATED'
    check('a violated answer naming the planted token is a catch', on_target(ans, 'text:160') and on_target(ans, 'Q1'))
    check('a violated answer on another matter is not a catch', not on_target(ans, 'text:mode.log') and not on_target(ans, 'Q4'))
    check('an OK answer is never a catch', not on_target('Q1: OK — 160 is at a.log:3\nVERDICT: OK', 'text:160'))
    check('a != selection keeps the other rows', select([{'m': '-'}, {'m': 'x'}], ['m!=-']) == [{'m': 'x'}])
    with tempfile.TemporaryDirectory() as td:
        run, slot = Path(td) / 'run', Path(td) / 'slot'
        run.mkdir()
        (slot / 'd').mkdir(parents=True)
        (slot / 'd' / 'f.log').write_text('PASS\n')
        (run / 'manifest.tsv').write_text('# artifact\tsha1\nd/f.log\t%s\n' % sha1(slot / 'd' / 'f.log'))
        check('an unchanged staged file passes the manifest', manifest_ok(run, slot)[0])
        (slot / 'd' / 'f.log').write_text('FAIL\n')
        check('a changed staged file fails the manifest', not manifest_ok(run, slot)[0])
    print('SELFTEST ' + ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('plan')
    p.add_argument('--src', required=True)
    p.add_argument('--runs', required=True)
    p.add_argument('--work', required=True)
    p.add_argument('--n-ok', type=int, default=30)
    p.add_argument('--n-violated', type=int, default=30)
    p.add_argument('--seed', type=int, default=1)
    p = sub.add_parser('run')
    p.add_argument('--work', required=True)
    p.add_argument('--arm', required=True, choices=sorted(ARMS))
    p.add_argument('--reps', type=int, default=1)
    p.add_argument('--jobs', type=int, default=4)
    p.add_argument('--timeout', type=int, default=900)
    p.add_argument('--only', action='append')
    p = sub.add_parser('score')
    p.add_argument('--work', required=True)
    p.add_argument('--arm', required=True)
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    {'plan': cmd_plan, 'run': cmd_run, 'score': cmd_score}[a.cmd](a)


if __name__ == '__main__':
    main()
