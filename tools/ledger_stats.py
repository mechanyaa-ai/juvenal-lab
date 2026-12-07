#!/usr/bin/env python3
"""ledger_stats.py - the shape of a rule-checker's ledger: how often it objects, how often its
planted control is caught, and how many runs an action takes to pass.

Reads the ledger and run directories of a project that keeps them as Vampire Saved does
(tests/rulecheck/ledger.tsv, tests/rulecheck/runs/<id>/meta.tsv). Both are tracked, public files.

  ledger_stats.py <project>/tests/rulecheck
  ledger_stats.py --selftest

What the figures can and cannot say. A planted control that is always caught shows the checker
can object; it does not show the checker can stay quiet, so it cannot tell a discerning checker
from one that always objects. The share of first submissions that pass, and the number of runs
an action takes to pass, are the figures that bear on that.
"""
import csv
import sys
from collections import Counter
from pathlib import Path


def read_ledger(root):
    with open(Path(root) / 'ledger.tsv') as f:
        return list(csv.DictReader((l for l in f if not l.startswith('#')), delimiter='\t'))


def read_meta(root, run):
    p = Path(root) / 'runs' / run / 'meta.tsv'
    d = {}
    if p.exists():
        for line in p.read_text().splitlines():
            k, _, v = line.partition('\t')
            d[k] = v
    return d


def chains(rows, action_of):
    """Group runs by the action they check (the first run's id), in ledger order."""
    out = {}
    for r in rows:
        a = action_of(r['id'])
        if a:
            out.setdefault(a, []).append(r)
    return out


def summarise(rows, action_of):
    real = [r for r in rows if r['decision'] != 'calibration']
    s = dict(rows=len(rows), real=len(real))
    s['verdict'] = Counter(r['verdict'] for r in real)
    s['control'] = Counter(r['control_verdict'] for r in rows)
    s['by_decision'] = {k: Counter(r['verdict'] for r in real if r['decision'] == k) for k in sorted({r['decision'] for r in real})}
    s['questions'] = Counter(q for r in real if r['verdict'] == 'VIOLATED' for q in r['violated'].split())
    s['unresolved'] = sum(1 for r in real if r['verdict'] == 'VIOLATED' and r['resolution'] in ('', '-'))
    ch = chains(real, action_of)
    s['actions'] = len(ch)
    s['first'] = Counter(v[0]['verdict'] for v in ch.values())
    until = []
    for v in ch.values():
        k = next((i + 1 for i, r in enumerate(v) if r['verdict'] == 'OK'), None)
        until.append(k)
    s['never_ok'] = until.count(None)
    got = sorted(k for k in until if k)
    s['median_runs_to_ok'] = got[len(got) // 2] if got else None
    s['max_runs_to_ok'] = got[-1] if got else None
    s['runs_to_ok'] = Counter(got)
    return s


def selftest():
    bad = []

    def check(name, cond):
        print(('ok   ' if cond else 'FAIL ') + name)
        if not cond:
            bad.append(name)
    mk = lambda i, d, v, q='-', c='CAUGHT', res='-': dict(id=i, decision=d, verdict=v, violated=q, control_verdict=c, resolution=res)
    rows = [mk('1', 'calibration', 'VIOLATED', 'Q1'), mk('2', 'build', 'VIOLATED', 'Q1 Q4', res='fixed'), mk('3', 'build', 'VIOLATED', 'Q1'),
            mk('4', 'build', 'OK'), mk('5', 'freeze', 'OK'), mk('6', 'freeze', 'VOID', c='DEAD')]
    act = {'2': '2', '3': '2', '4': '2', '5': '5'}.get
    s = summarise(rows, act)
    check('calibration rows are left out of the real runs', s['real'] == 5 and s['rows'] == 6)
    check('a dead control is counted', s['control']['DEAD'] == 1 and s['control']['CAUGHT'] == 5)
    check('questions are counted on violated real runs only', s['questions'] == Counter({'Q1': 2, 'Q4': 1}))
    check('an unresolved violated run is counted', s['unresolved'] == 1)
    check('an action that passes on its third run takes three', s['runs_to_ok'] == Counter({3: 1, 1: 1}) and s['first'] == Counter({'VIOLATED': 1, 'OK': 1}))
    check('a run with no action is in no chain', s['actions'] == 2)
    print('SELFTEST ' + ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main():
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    root = sys.argv[1]
    rows = read_ledger(root)
    s = summarise(rows, lambda i: read_meta(root, i).get('action'))
    print('MEASURED %d ledger rows, %d real runs (the rest calibrations)' % (s['rows'], s['real']))
    print('planted control over all rows: %s' % dict(s['control']))
    print('real runs by verdict: %s' % dict(s['verdict']))
    for k, v in s['by_decision'].items():
        print('  %-15s %s' % (k, dict(v)))
    print('questions violated on real runs: %s' % dict(s['questions'].most_common()))
    print('violated real runs with no resolution recorded: %d' % s['unresolved'])
    print('actions with a recorded chain (meta.tsv `action`): %d' % s['actions'])
    print('  first run of the action: %s' % dict(s['first']))
    print('  runs until the first OK: median %s, most %s, never %d; distribution %s' % (
        s['median_runs_to_ok'], s['max_runs_to_ok'], s['never_ok'], sorted(s['runs_to_ok'].items())))


if __name__ == '__main__':
    main()
