#!/usr/bin/env python3
"""swarm_cost.py - what a session's checking costs, beside what its work costs.

Reads a Claude Code project directory (main sessions and their subagents' transcripts) and
prices every API call from its recorded token usage. Each call is put in one bucket:

  the orchestrator's own calls, by the state it was in when it made them:
    work     anything else
    check    from a `rulecheck.py prepare` call to the result of the `record` that reports the verdict
             (staging the packet, spawning the readers, waiting, collecting)
    answer   from a VIOLATED verdict to the `resolve` that answers it (the work a finding caused)
  each subagent's calls, by its type; rule-checker readers are split into the evidence family and
  the procedure family (a prompt that asks QP1).

So "check" + the readers is what running the check costs, and "answer" is what its findings cost
to act on. Writing the claim before `prepare` is in "work": the split under-counts the check there.

Prices are USD per million tokens at list, in data/prices.tsv; a model without a row is priced as
the row named `default`, and the output says how many tokens that covered.

  swarm_cost.py <project dir> --out build/cost [--era name:from:to ...]
  swarm_cost.py --selftest
"""
import argparse
import csv
import glob
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

RC = re.compile(r"""rulecheck\.py[\s"',\\]+(prepare|record|resolve|withdraw)\b(?![\s"',\\]+(?:-h|--help))""")  # also a call made through subprocess
TOUCH = re.compile(r'rulecheck|rule-checker|verdict_')
HERE = Path(__file__).resolve().parent.parent


def prices(path=HERE / 'data' / 'prices.tsv'):
    out = {}
    for r in csv.DictReader((l for l in open(path) if not l.startswith('#')), delimiter='\t'):
        out[r['model']] = {k: float(r[k]) for k in ('input', 'write_5m', 'write_1h', 'read', 'output')}
    return out


def cost(u, p):
    cc = u.get('cache_creation') or {}
    w1 = cc.get('ephemeral_1h_input_tokens')
    w5 = cc.get('ephemeral_5m_input_tokens')
    if w1 is None and w5 is None:
        w1, w5 = u.get('cache_creation_input_tokens', 0), 0
    return (u.get('input_tokens', 0) * p['input'] + (w5 or 0) * p['write_5m'] + (w1 or 0) * p['write_1h']
            + u.get('cache_read_input_tokens', 0) * p['read'] + u.get('output_tokens', 0) * p['output']) / 1e6


def flat(content):
    if isinstance(content, str):
        return content
    return '\n'.join(b.get('text', '') if b.get('type') == 'text' else flat(b.get('content')) if b.get('type') == 'tool_result' else ''
                     for b in content or [] if isinstance(b, dict))


def calls(path):
    """Yield (message id, model, usage, state, first prompt text) per API call of one transcript, in order."""
    state, pending, seen, first, touched = 'work', {}, {}, None, set()
    order = []
    for line in open(path, errors='replace'):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        m = d.get('message') or {}
        if d.get('type') == 'user':
            c = m.get('content')
            if first is None:
                first = flat(c)[:4000]
            for b in c if isinstance(c, list) else []:
                if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('tool_use_id') in pending:
                    verb = pending.pop(b['tool_use_id'])
                    text = flat(b.get('content'))
                    if verb == 'record':
                        state = 'answer' if re.search(r'^VERDICT: VIOLATED', text, re.M) else 'work' if re.search(r'^VERDICT: OK', text, re.M) else state
                    elif verb == 'resolve' and text.lstrip().startswith('resolved'):
                        state = 'work'
                    elif verb == 'withdraw' and not b.get('is_error'):
                        state = 'work'
        elif d.get('type') == 'assistant':
            mid = m.get('id')
            if mid not in seen:
                order.append(mid)
                seen[mid] = [m.get('model'), m.get('usage') or {}, state]
            elif m.get('usage'):
                seen[mid][1] = m['usage']
            for b in m.get('content') or []:
                if isinstance(b, dict) and b.get('type') == 'tool_use' and TOUCH.search(json.dumps(b.get('input') or {})):
                    touched.add(mid)
                if isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == 'Bash':
                    x = RC.search((b.get('input') or {}).get('command', ''))
                    if x:
                        pending[b['id']] = x.group(1)
                        if x.group(1) == 'prepare':
                            state = 'check'
                            seen[mid][2] = 'check'
    for mid in order:
        model, usage, st = seen[mid]
        if st == 'check':
            st = 'check:touch' if mid in touched else 'check:other'
        yield mid, model, usage, st, first or ''


def session(path, P, fallback):
    """One main session and its subagents -> {bucket: [usd, calls, tokens]}, day, tokens priced by fallback."""
    out = defaultdict(lambda: [0.0, 0, 0])
    unknown = 0
    day = None
    for line in open(path, errors='replace'):
        if '"timestamp"' in line:
            try:
                day = json.loads(line).get('timestamp', '')[:10]
            except ValueError:
                continue
            if day:
                break

    def add(bucket, model, u):
        nonlocal unknown
        p = P.get(model)
        tok = sum(u.get(k, 0) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens'))
        if p is None:
            p = P[fallback]
            unknown += tok
        b = out[bucket]
        b[0] += cost(u, p)
        b[1] += 1
        b[2] += tok
    for _, model, u, state, _ in calls(path):
        if model and model != '<synthetic>':
            add('orchestrator:' + state, model, u)
    sub = path[:-6] + '/subagents'
    for meta in glob.glob(sub + '/agent-*.meta.json'):
        try:
            kind = json.load(open(meta)).get('agentType') or '?'
        except ValueError:
            kind = '?'
        t = meta[:-10] + '.jsonl'
        if not os.path.exists(t):
            continue
        rows = list(calls(t))
        if kind == 'rule-checker':
            kind += ':procedure' if rows and 'QP1' in rows[0][4] else ':evidence'
        for _, model, u, _, _ in rows:
            if model and model != '<synthetic>':
                add('agent:' + kind, model, u)
    return out, day, unknown


def selftest():
    import tempfile
    bad = []

    def check(name, cond):
        print(('ok   ' if cond else 'FAIL ') + name)
        if not cond:
            bad.append(name)
    P = {'m': dict(input=1, write_5m=2, write_1h=4, read=0.5, output=10)}
    u = dict(input_tokens=1e6, cache_creation_input_tokens=3e6, cache_creation=dict(ephemeral_1h_input_tokens=1e6, ephemeral_5m_input_tokens=2e6),
             cache_read_input_tokens=2e6, output_tokens=1e6)
    check('a call is priced per kind of token', abs(cost(u, P['m']) - (1 + 4 + 4 + 1 + 10)) < 1e-9)
    check('a write with no split is priced as a one-hour write', cost(dict(cache_creation_input_tokens=1e6), P['m']) == 4)

    def A(mid, cmd=None, tid=None):
        c = [{'type': 'tool_use', 'name': 'Bash', 'id': tid, 'input': {'command': cmd}}] if cmd else [{'type': 'text', 'text': 'x'}]
        return json.dumps({'type': 'assistant', 'timestamp': '2026-01-02T00:00:00Z', 'message': {'id': mid, 'model': 'm', 'usage': {'output_tokens': 1e6}, 'content': c}})

    def R(tid, text):
        return json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': tid, 'content': text}]}})
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 's.jsonl')
        open(p, 'w').write('\n'.join([
            A('1'), A('2', 'python3 tools/rulecheck.py prepare --decision build', 't1'), R('t1', 'prepared run 1'), A('3'),
            A('4', 'python3 tools/rulecheck.py record 1', 't2'), R('t2', 'plant CAUGHT\nVERDICT: VIOLATED\nstops'), A('5'),
            A('6', 'python3 tools/rulecheck.py resolve 1 --how x', 't3'), R('t3', 'resolved 1: x'), A('7'),
            A('8', 'python3 tools/rulecheck.py prepare -h', 't4'), R('t4', 'usage'), A('9'), A('9'),
            A('10', 'python3 - <<EOF\nsubprocess.run(["tools/rulecheck.py", "prepare", "--decision"])\nEOF', 't5'), R('t5', 'prepared run 2'), A('11')]))
        st = [c[3] for c in calls(p)]
        check('calls are put in work, check and answer by the check\'s own commands', st == ['work', 'check:touch', 'check:other', 'check:touch', 'answer', 'answer', 'work', 'work', 'work', 'check:touch', 'check:other'])
        check('a help call does not open a check, a repeated message id is one call, and a prepare through subprocess opens one', len(st) == 11)
        os.makedirs(os.path.join(td, 's', 'subagents'))
        open(os.path.join(td, 's', 'subagents', 'agent-a.meta.json'), 'w').write('{"agentType": "rule-checker"}')
        open(os.path.join(td, 's', 'subagents', 'agent-a.jsonl'), 'w').write(json.dumps({'type': 'user', 'message': {'content': 'answer QP1 to QP5'}}) + '\n' + A('z'))
        out, day, unk = session(p, P, 'm')
        check('a session sums its buckets and its readers', round(out['orchestrator:check:touch'][0]) == 30 and round(out['orchestrator:check:other'][0]) == 20 and round(out['orchestrator:answer'][0]) == 20 and round(out['agent:rule-checker:procedure'][0]) == 10 and day == '2026-01-02')
        out, _, unk = session(p, {'other': P['m']}, 'other')
        check('a model with no price row is priced by the fallback and counted', unk > 0)
    print('SELFTEST ' + ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project', nargs='?')
    ap.add_argument('--out', default='build/cost')
    ap.add_argument('--era', action='append', default=[])
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    P = prices()
    eras = [e.split(':') for e in a.era] or [['all', '0000', '9999']]
    os.makedirs(a.out, exist_ok=True)
    tot = {e[0]: defaultdict(lambda: [0.0, 0, 0]) for e in eras}
    nsess = defaultdict(int)
    unknown = alltok = 0
    with open(os.path.join(a.out, 'sessions.tsv'), 'w') as f:
        f.write('session\tday\tera\tbucket\tusd\tcalls\ttokens\n')
        for path in sorted(glob.glob(os.path.join(a.project, '*.jsonl'))):
            out, day, unk = session(path, P, 'default')
            unknown += unk
            era = next((e[0] for e in eras if day and e[1] <= day < e[2]), None)
            if era is None:
                continue
            nsess[era] += 1
            for b, (usd, n, tok) in sorted(out.items()):
                f.write('%s\t%s\t%s\t%s\t%.2f\t%d\t%d\n' % (os.path.basename(path)[:8], day, era, b, usd, n, tok))
                t = tot[era][b]
                t[0] += usd
                t[1] += n
                t[2] += tok
                alltok += tok
    print('MEASURED at list price (data/prices.tsv); %.1f%% of tokens were priced by the default row' % (100.0 * unknown / max(alltok, 1)))
    buckets = sorted({b for e in tot.values() for b in e})
    print('bucket\t' + '\t'.join('%s (%d sessions)' % (e[0], nsess[e[0]]) for e in eras))
    for b in buckets:
        print(b + '\t' + '\t'.join('%.0f USD %4.1f%%' % (tot[e[0]][b][0], 100 * tot[e[0]][b][0] / max(sum(v[0] for v in tot[e[0]].values()), 1e-9)) for e in eras))
    print('total\t' + '\t'.join('%.0f USD' % sum(v[0] for v in tot[e[0]].values()) for e in eras))


if __name__ == '__main__':
    main()
