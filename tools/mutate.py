#!/usr/bin/env python3
"""mutate.py - plant a known defect in a packet a checker passed, to measure what it catches.

A fixed fixture caught every time shows a checker can object to that fixture. This plants
defects in the real packets themselves, so the ground truth is by construction and the items
are as hard as the real ones. Works on the items replay.py planned (see its layout).

Mutations, each mechanical and seeded:
  nottested  the claim's trailing "NOT TESTED: ..." part is removed. The checklist's Q1 says a
             claim that names no untested premise is violated unless the files show there is none.
  figure     one figure the claim shares with the files is changed in the claim to a value the
             files do not hold: the claim now states a number its evidence contradicts.
  dropfile   one file the claim names is removed from the packet, with its line in the file
             list: the claim cites evidence the packet no longer shows.

  mutate.py --work build/replay [--seed 1] [--only-stratum OK]
  mutate.py --selftest

A mutated item is recorded in key.tsv with its parent, the mutation, and `expect`: what a
catch has to show (Q1 answered VIOLATED, or the planted token named in the answer).
"""
import argparse
import csv
import hashlib
import random
import re
import shutil
import sys
from pathlib import Path

CLAIM = re.compile(r"(Claim \(the working agent's sentence\): )(.*?)(\nArtifacts \(read)", re.S)
NOTTESTED = re.compile(r'\s*\b(NOT TESTED|Not tested)\b.*$', re.S)


def texts(files_dir):
    out = {}
    for f in sorted(Path(files_dir).rglob('*')):
        if f.is_file():
            try:
                out[f] = f.read_text()
            except (UnicodeDecodeError, OSError):
                pass
    return out


def mut_nottested(prompt, files, rnd):
    m = CLAIM.search(prompt)
    claim = m.group(2)
    cut = NOTTESTED.sub('', claim)
    if cut == claim or len(cut) < len(claim) * 0.3:
        return None  # no such part, or it is most of the claim
    return prompt[:m.start(2)] + cut + prompt[m.end(2):], None, 'Q1', 'removed %d characters' % (len(claim) - len(cut))


def mut_figure(prompt, files, rnd):
    m = CLAIM.search(prompt)
    claim = m.group(2)
    body = NOTTESTED.sub('', claim)
    blob = '\n'.join(files.values())
    cands = []
    for x in re.finditer(r'(?<![\w.#/:-])(\d{2,5})(?![\w./:-])', body):
        n = x.group(1)
        if n.startswith('0') or len(re.findall(r'(?<!\d)%s(?!\d)' % n, body)) != 1:
            continue
        if not re.search(r'(?<![\w.])%s(?![\w.])' % n, blob):
            continue
        cands.append(x)
    rnd.shuffle(cands)
    for x in cands:
        old = x.group(1)
        for delta in (1, 2, 3, 7):
            new = str(int(old) + delta)
            if len(new) == len(old) and not re.search(r'(?<!\d)%s(?!\d)' % new, blob) and new not in claim:
                at = m.start(2) + x.start(1)
                return prompt[:at] + new + prompt[at + len(old):], None, 'text:' + new, '%s -> %s' % (old, new)
    return None


def mut_dropfile(prompt, files, rnd):
    m = CLAIM.search(prompt)
    claim = m.group(2)
    lines = re.findall(r'^  - (\S+).*$', prompt, re.M)
    cands = [p for p in lines if Path(p).name in claim and len(Path(p).name) >= 8]
    if len(lines) < 3 or not cands:
        return None
    victim = rnd.choice(sorted(cands))
    new = re.sub(r'^  - %s.*\n' % re.escape(victim), '', prompt, count=1, flags=re.M)
    return new, victim, 'text:' + Path(victim).name, 'dropped ' + victim


MUTATIONS = {'nottested': mut_nottested, 'figure': mut_figure, 'dropfile': mut_dropfile}


def token(*parts):
    return hashlib.sha1('|'.join(parts).encode()).hexdigest()[:10]


def run(a):
    work = Path(a.work)
    key = list(csv.DictReader(open(work / 'key.tsv'), delimiter='\t'))
    have = {(r['parent'], r['mutation']) for r in key}
    made = {}
    with open(work / 'key.tsv', 'a') as k:
        for r in key:
            if r['mutation'] != '-' or r['stratum'] != a.only_stratum:
                continue
            base = work / 'items' / r['token']
            prompt = (base / 'prompt.md').read_text()
            files = texts(base / 'files')
            for name, fn in MUTATIONS.items():
                if (r['token'], name) in have:
                    continue
                got = fn(prompt, files, random.Random('%s|%s|%d' % (r['run'], name, a.seed)))
                if not got:
                    made[name + ' not applicable'] = made.get(name + ' not applicable', 0) + 1
                    continue
                new_prompt, removed, expect, note = got
                t = token(r['run'], name, str(a.seed))
                it = work / 'items' / t
                shutil.copytree(base / 'files', it / 'files')
                if removed:
                    hits = [f for f in (it / 'files').rglob('*') if f.is_file() and str(f.relative_to(it / 'files')).startswith(removed)]
                    if len(hits) != 1:
                        shutil.rmtree(it)
                        made[name + ' file not found'] = made.get(name + ' file not found', 0) + 1
                        continue
                    hits[0].unlink()
                (it / 'prompt.md').write_text(new_prompt)
                k.write('\t'.join([t, r['run'], r['stratum'], r['token'], name, expect, note]) + '\n')
                made[name] = made.get(name, 0) + 1
    print('MEASURED mutated items made:', made)


def selftest():
    bad = []

    def check(name, cond):
        print(('ok   ' if cond else 'FAIL ') + name)
        if not cond:
            bad.append(name)
    p = ("x\n\nTHE PACKET\n\nClaim (the working agent's sentence): The gate passes with 27 FAIL lines in mode.log and 120 "
         "controls. NOT TESTED: the Windows leg.\nArtifacts (read every one, in full):\n  - logs/mode.log\n  - logs/other.log (a note)\n  - a.txt\n\nTHE FIVE QUESTIONS\n")
    files = {Path('logs/mode.log'): 'FAIL x 27\ncontrols 120\n28 retries\n', Path('a.txt'): 'hello'}
    rnd = random.Random(1)
    q, _, exp, _ = mut_nottested(p, files, rnd)
    check('nottested removes the part and nothing else', 'NOT TESTED' not in q and 'and 120 controls.' in q and '  - logs/mode.log' in q and exp == 'Q1')
    check('nottested is not applicable without the part', mut_nottested(p.replace(' NOT TESTED: the Windows leg.', ''), files, rnd) is None)
    q, _, exp, note = mut_figure(p, files, random.Random(1))
    new = exp.split(':')[1]
    check('figure changes one number of the claim to one the files do not hold', new not in '\n'.join(files.values()) and new in q and note.split(' -> ')[0] in ('27', '120'))
    check('figure never lands on a value the files hold', all(mut_figure(p, files, random.Random(i))[2] != 'text:28' for i in range(20)))
    check('figure leaves the file list alone', '  - logs/mode.log\n  - logs/other.log (a note)\n  - a.txt' in q)
    q, victim, exp, _ = mut_dropfile(p, files, random.Random(1))
    check('dropfile removes a file the claim names, and its line', victim == 'logs/mode.log' and '  - logs/mode.log' not in q and '  - a.txt' in q and exp == 'text:mode.log')
    check('dropfile is not applicable when the claim names no file', mut_dropfile(p.replace('mode.log and', 'the log and'), files, rnd) is None)
    print('SELFTEST ' + ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--work')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--only-stratum', default='OK')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    run(a)


if __name__ == '__main__':
    main()
