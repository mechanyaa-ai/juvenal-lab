#!/usr/bin/env python3
"""fig_binding.py — does each `FIG <name> = <value> <- C<n>` of a measurer rest on command n's own output?

A measurer's spec lists its commands as `C1:`, `C2:` ... and its report cites one per figure. For every
measurer transcript under a Claude Code project directory this tool

  1. reads the spec's commands from the prompt,
  2. pairs every Bash call the worker made with the spec command(s) it carries (or with none: OFFSPEC),
  3. classifies each reported FIG line by where its value sits:

  VERBATIM  every line of the value, whitespace folded and bracketed remarks dropped, is in the cited command's output
  BOUND     every number and hash of the value is in the cited command's output
  OTHER     some token is missing from the cited command's output but sits in another command's output
  ABSENT    some token is in no command output of this worker at all
  NOCMD     the cited command was never run (no Bash call resembles it)
  EMPTY     the value is not verbatim in the output and holds no number or hash to check

It also counts, per worker, the spec commands never run and the Bash calls outside the spec.
OTHER and ABSENT are CANDIDATES: a figure honestly derived (a count, a difference) lands in ABSENT.
Reads transcripts; writes only where --out points. Run --selftest first.
"""
import argparse, collections, csv, difflib, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report_fidelity import text_of  # noqa: E402

CMD = re.compile(r"(?m)^\s*(C\d+):[ \t]*")
SECTION = re.compile(r"(?m)^\s*(?:RETURN|MUST NOT|STOP|INPUTS|TASK)\s*:")
FIGLINE = re.compile(r"(?m)^\s*FIG\s+(.+?)\s*=\s*(.*?)\s*<-\s*(C\d+)\b(.*)$")
NEXT = re.compile(r"(?m)^\s*(?:FIG\s|NOT MEASURED)")
TOKEN = re.compile(r"(?<![\w.])(?:0x[0-9a-fA-F]+|[0-9a-f]{7,40}|\d[\d,]*(?:\.\d+)?)(?![\w])")
BACKGROUND = "was moved to the background"
PAREN = re.compile(r"\([^()\n]*\)")


def fold(s):
    return re.sub(r"\s+", " ", s).strip()


def spec_commands(prompt):
    m = re.search(r"(?m)^\s*COMMANDS\s*:", prompt)
    if not m:
        return {}
    body = prompt[m.end():]
    end = SECTION.search(body)
    body = body[:end.start()] if end else body
    out, hits = {}, list(CMD.finditer(body))
    for i, h in enumerate(hits):
        out.setdefault(h.group(1), fold(body[h.end():hits[i + 1].start() if i + 1 < len(hits) else len(body)]))
    return out


def read_measurer(path):
    """-> prompt, report, [(command, output, truncated)] in call order; a non-Bash tool result is a call with command None"""
    prompt, calls, pending, texts, handback, seen = [], [], {}, [], None, False
    for line in open(path, errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t, m = r.get("type"), r.get("message") or {}
        c = m.get("content") if isinstance(m, dict) else None
        if t == "user":
            if isinstance(c, str):
                prompt.append(c) if not seen else calls.append([None, c])
                continue
            for b in c or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    prompt.append(b.get("text", "")) if not seen else calls.append([None, b.get("text", "")])
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                    s = text_of(b.get("content"))
                    calls[pending.pop(b["tool_use_id"])][1] = s
        elif t == "assistant":
            seen = True
            for b in c or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and b.get("text", "").strip():
                    texts.append(b["text"])
                elif b.get("type") == "tool_use":
                    inp = b.get("input") or {}
                    if b.get("name") == "SubagentHandback":
                        handback = inp.get("message") or json.dumps(inp)
                    else:
                        pending[b.get("id")] = len(calls)
                        calls.append([inp.get("command", "") if b.get("name") == "Bash" else None, ""])
    report = handback if handback is not None else (texts[-1] if texts else "")
    return "\n".join(prompt), report, [(c, o, "Output too large" in o or "persisted-output" in o) for c, o in calls]


CD = re.compile(r"^cd \S+ && ")


def pair(spec, calls, floor=0.6, tie=0.05):
    """each Bash call -> the spec commands it carries ([] = outside the spec).

    A call that contains the text of several spec commands (chained by the worker) carries them all.
    Otherwise it carries the one it most resembles; near-ties go to the first command not yet run,
    since a spec's commands are near-duplicates of each other more often than they are run out of order.
    """
    bare = {n: CD.sub("", t) for n, t in spec.items()}
    out, done = [], set()
    for cmd, _, _ in calls:
        if cmd is None:
            out.append([])
            continue
        f = CD.sub("", fold(cmd))
        inside = [n for n, t in bare.items() if t and t in f]
        if not inside:
            score = {n: (0.7 if t and f in t and len(f) >= 0.5 * len(t) else
                         difflib.SequenceMatcher(None, f, t, autojunk=False).ratio()) for n, t in bare.items()}
            top = max(score.values(), default=0.0)
            if top >= floor:
                near = [n for n in spec if score[n] >= top - tie]
                inside = [next((n for n in near if n not in done), max(near, key=score.get))]
        done.update(inside)
        out.append(inside)
    return out


def fig_lines(report):
    out = []
    hits = list(FIGLINE.finditer(report))
    for h in hits:
        tail = report[h.end():]
        nxt = NEXT.search(tail)
        cont = tail[:nxt.start()] if nxt else tail
        value = h.group(2) if h.group(2).strip() else cont      # `FIG x = <- C2` then the lines below
        out.append((h.group(1), value, h.group(3)))
    return out


def tokens(value):
    return list(dict.fromkeys(m.group(0) for m in TOKEN.finditer(PAREN.sub(" ", value))))


def has(tok, text):
    pats = [rf"(?<![\w.]){re.escape(tok)}(?![\w])"]
    if re.fullmatch(r"[0-9a-f]{7,40}", tok) and not tok.isdigit():
        pats.append(rf"(?<![\w.]){tok}[0-9a-f]*(?![\w])")       # an abbreviated hash
    plain = tok.replace(",", "")
    if plain.isdigit():
        pats += [rf"(?<![\d.,]){re.escape(plain)}(?![\d])", rf"(?<![\d.]){re.escape(f'{int(plain):,}')}(?!\d)"]
    return any(re.search(p, text) for p in pats)


def classify(value, cited, outputs):
    """outputs: {Cn: joined output of the calls paired with it}; '*' key holds every output"""
    if cited not in outputs:
        return "NOCMD", []
    own, every = outputs[cited], outputs["*"]
    toks = tokens(value)
    lines = [fold(x) for x in PAREN.sub(" ", value).splitlines() if fold(x)]
    if lines and all(x in fold(own) for x in lines):
        return "VERBATIM", []
    if not toks:
        return "EMPTY", []
    miss = [t for t in toks if not has(t, own)]
    if not miss:
        return "BOUND", []
    gone = [t for t in miss if not has(t, every)]
    return ("ABSENT", gone) if gone else ("OTHER", miss)


def analyse(path):
    prompt, report, calls = read_measurer(path)
    spec = spec_commands(prompt)
    paired = pair(spec, calls)
    outputs, moved = collections.defaultdict(str), []
    for (cmd, out, _), name in zip(calls, paired):
        outputs["*"] += "\n" + out
        for m in moved:                                   # the harness moved command m to the background:
            outputs[m] += "\n" + out                      # whatever the worker read afterwards may be its output
        for n in name:
            outputs[n] += "\n" + out
            if BACKGROUND in out:
                moved.append(n)
    outputs["*"] += ""
    figs = [(n, v, c) + classify(v, c, outputs) for n, v, c in fig_lines(report)]
    return dict(spec=spec, calls=calls, paired=paired, figs=figs, report=report, moved=moved,
                unrun=[n for n in spec if not any(n in x for x in paired)],
                chained=sum(1 for x in paired if len(x) > 1),
                offspec=[c for (c, _, _), n in zip(calls, paired) if not n and c is not None],
                truncated=any(t for _, _, t in calls), not_measured=len(re.findall(r"(?m)^\s*NOT MEASURED", report)))


def selftest():
    def tx(report, calls):
        rows = [{"type": "user", "message": {"content": "TASK: count\n\nCOMMANDS:\nC1: wc -l a.txt\nC2: grep -c x  b.txt\n"
                 "C3: shasum c.bin\n\nRETURN:\nFIG <name> = <value> <- C<n>\n"}}]
        for i, (cmd, out) in enumerate(calls):
            rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": cmd}}]}})
            rows.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": out}]}})
        rows.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "SubagentHandback", "input": {"message": report}}]}})
        p = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"fb_selftest_{os.getpid()}.jsonl")
        with open(p, "w") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        a = analyse(p)
        os.remove(p)
        return a
    b = tx("FIG n = 5 <- C2", [("wc -l a.txt && echo --- && grep -c x b.txt", "14 a.txt\n---\n5"), ("shasum  c.bin", "ab12cd34ef  c.bin")])
    a = tx("FIG lines = 14 <- C1\nFIG hits = 14 <- C2\nFIG wrong = 13 <- C1\nFIG total = 21 <- C2\nFIG sha = <- C3\nFIG short = 30d17c5f2d... <- C1\nFIG two = <- C1\n"
           "      14 a.txt\n      (as printed)\nNOT MEASURED: z — no command",
           [("wc -l a.txt", "      14 a.txt\n30d17c5f2dd5c6ca7a429b1c262864c734610043  a.txt"), ("grep -c x b.txt", "7"), ("ls -la", "total 13")])
    got = {n: c for n, _, _, c, _ in a["figs"]}
    checks = {
        "a figure in its cited command's output is bound": got.get("lines") in ("BOUND", "VERBATIM"),
        "a figure printed by another command, not the cited one, is OTHER": got.get("hits") == "OTHER",
        "13 reported where the cited command printed 14 is not bound": got.get("wrong") == "OTHER",
        "a figure no command printed is ABSENT": got.get("total") == "ABSENT",
        "a figure citing a command never run is NOCMD": got.get("sha") == "NOCMD",
        "a value on the lines below its FIG line is read": got.get("two") == "VERBATIM",
        "an abbreviated hash is bound to the full one": got.get("short") in ("BOUND", "VERBATIM"),
        "the spec command never run is counted": a["unrun"] == ["C3"],
        "the Bash call outside the spec is counted": a["offspec"] == ["ls -la"],
        "a call chaining two spec commands carries both, and nothing is left unrun": b["paired"][0] == ["C1", "C2"] and b["unrun"] == [],
        "a figure from a chained call is bound": b["figs"][0][3] in ("BOUND", "VERBATIM"),
        "whitespace differences still pair a call with its spec command": a["paired"][:2] == [["C1"], ["C2"]],
    }
    for k, v in checks.items():
        print(("ok   " if v else "FAIL ") + k)
    return 0 if all(checks.values()) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", help="a ~/.claude/projects/<project> directory")
    ap.add_argument("--out", help="directory for binding_workers.tsv and binding_figs.tsv")
    ap.add_argument("--type", default="measurer", help="agentType to read (default measurer)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    os.makedirs(a.out, exist_ok=True)
    wf = csv.writer(open(os.path.join(a.out, "binding_workers.tsv"), "w"), delimiter="\t")
    ff = csv.writer(open(os.path.join(a.out, "binding_figs.tsv"), "w"), delimiter="\t")
    classes = "VERBATIM BOUND OTHER ABSENT NOCMD EMPTY".split()
    wf.writerow("session agent spec_cmds bash_calls unrun offspec chained moved truncated not_measured figs".split() + classes)
    ff.writerow("session agent name cited class missing value".split())
    n = 0
    for p in sorted(glob.glob(os.path.join(a.project, "*", "subagents", "*.jsonl"))):
        try:
            if json.load(open(p[:-6] + ".meta.json")).get("agentType") != a.type:
                continue
        except (OSError, ValueError):
            continue
        r, n = analyse(p), n + 1
        sess, agent = p.split(os.sep)[-3][:8], os.path.basename(p)[6:-6]
        k = collections.Counter(f[3] for f in r["figs"])
        wf.writerow([sess, agent, len(r["spec"]), sum(1 for c, _, _ in r["calls"] if c is not None), len(r["unrun"]), len(r["offspec"]),
                     r["chained"], len(r["moved"]), int(r["truncated"]),
                     r["not_measured"], len(r["figs"])] + [k[c] for c in classes])
        for name, value, cited, cls, miss in r["figs"]:
            ff.writerow([sess, agent, name, cited, cls, " ".join(miss), fold(value)[:300]])
    print(f"{n} {a.type} transcripts -> {a.out}")


if __name__ == "__main__":
    main()
