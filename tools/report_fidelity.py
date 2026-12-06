#!/usr/bin/env python3
"""report_fidelity.py — does a worker agent's report rest on what its own tools returned?

For every subagent transcript under a Claude Code project directory, take the worker's final REPORT and
classify each FIGURE in it by where the worker could have got it:

  RESULT  a tool result the worker itself received contains it            (measured by the worker)
  INPUT   only a tool input the worker itself wrote contains it           (typed by the worker, e.g. in a command)
  PROMPT  only the prompt / attachments handed to the worker contain it   (echoed, not measured)
  LINE    only a line-number prefix of a file the worker Read matches it   (a line citation, or a coincidence)
  NONE    nothing in the worker's transcript contains it                  (derived, counted by eye, or invented)

NONE and PROMPT are CANDIDATES, not verdicts: stated arithmetic and honest quotation land there too.
The tool reads transcripts and writes only where --out points. Run --selftest first: it must fire on
an echoed and on an invented figure and stay quiet on a sourced one.

The figure definition follows the idea of VampireSaved's tools/agent/extract.py (W# lines), rewritten here.
"""
import argparse, collections, csv, glob, json, os, re, sys

FIG = re.compile(r"(?<![\w#.:/-])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{2,})(?![\w-]|\.\d|:\d)")
YEAR = re.compile(r"^20[2-3]\d$")
LINENO = re.compile(r"(?m)^\s*\d+(?:\t|→)")          # the Read tool's line-number prefix: not content


def figures(text):
    out = []
    for m in FIG.finditer(text):
        f = m.group(1).replace(",", "")
        if YEAR.match(f) or f in out:
            continue
        out.append(f)
    return out


def holds(fig, text):
    pats = [rf"(?<![\d.]){re.escape(fig)}(?!\d)"]
    if fig.isdigit() and len(fig) > 3:
        pats.append(rf"(?<![\d.]){re.escape(f'{int(fig):,}')}(?!\d)")
    return any(re.search(p, text) for p in pats)


def text_of(content):
    if isinstance(content, str):
        return content
    out = []
    for b in content or []:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            out.append(b.get("text", ""))
        elif b.get("type") == "tool_result":
            out.append(text_of(b.get("content")))
    return "\n".join(out)


def read_worker(path):
    """-> dict(prompt, results, inputs, report, model, effort, tools, truncated)"""
    prompt, results, inputs, texts, handback, raw = [], [], [], [], None, []
    models, efforts, tools, truncated, seen_assistant = collections.Counter(), collections.Counter(), 0, False, False
    for line in open(path, errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t, m = r.get("type"), r.get("message") or {}
        c = m.get("content") if isinstance(m, dict) else None
        if t == "attachment":
            prompt.append(json.dumps(r.get("attachment", ""))[:200000])
        elif t == "user":
            if isinstance(c, str):
                (prompt if not seen_assistant else results).append(c)
            else:
                for b in c or []:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        s = text_of(b.get("content"))
                        if "Output too large" in s or "persisted-output" in s:
                            truncated = True
                        results.append(LINENO.sub("", s))
                        raw.append(s)
                    elif isinstance(b, dict) and b.get("type") == "text":
                        (prompt if not seen_assistant else results).append(b.get("text", ""))
        elif t == "assistant":
            seen_assistant = True
            if m.get("model"):
                models[m["model"]] += 1
            if r.get("effort"):
                efforts[r["effort"]] += 1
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
                        tools += 1
                        inputs.append(json.dumps(inp))
    report = handback if handback is not None else (texts[-1] if texts else "")
    return dict(prompt="\n".join(prompt), results="\n".join(results), raw="\n".join(raw), inputs="\n".join(inputs), report=report,
                model=(models.most_common(1) or [("?", 0)])[0][0], nmodels=len(models),
                effort=(efforts.most_common(1) or [("?", 0)])[0][0], tools=tools, truncated=truncated,
                via="handback" if handback is not None else ("text" if texts else "none"))


def classify(w):
    out = collections.OrderedDict()
    for f in figures(w["report"]):
        out[f] = ("RESULT" if holds(f, w["results"]) else "INPUT" if holds(f, w["inputs"])
                  else "PROMPT" if holds(f, w["prompt"]) else "LINE" if holds(f, w["raw"]) else "NONE")
    return out


def selftest():
    def tx(rows):
        p = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"rf_selftest_{os.getpid()}.jsonl")
        with open(p, "w") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        w = read_worker(p)
        os.remove(p)
        return classify(w)
    base = [{"type": "user", "message": {"content": "Check that the pin lands at 2550. See 14z-176 and #172."}},
            {"type": "assistant", "message": {"model": "m", "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "wc -l x # 7777"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "    42\tvalue 1,623 here\n    43\tratio 10.45"}]}}]
    got = tx(base + [{"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text":
            "Measured 1623 rows; pin at 2550; guess 4096; typed 7777; line 42; in 2026; issue #172; 10.45."}]}}])
    checks = {
        "sourced figure is RESULT (1,623 printed, 1623 said)": got.get("1623") == "RESULT",
        "decimal in a result is RESULT": got.get("10.45") == "RESULT",
        "echoed figure is PROMPT": got.get("2550") == "PROMPT",
        "invented figure is NONE": got.get("4096") == "NONE",
        "figure only in the worker's own command is INPUT": got.get("7777") == "INPUT",
        "a figure matching only a Read line number is LINE": got.get("42") == "LINE",
        "year and issue number are not figures": "2026" not in got and "172" not in got,
    }
    hb = tx(base + [{"type": "assistant", "message": {"model": "m", "content": [
            {"type": "text", "text": "Let me read 9999 files."},
            {"type": "tool_use", "name": "SubagentHandback", "input": {"message": "FIG n = 4096"}}]}}])
    checks["a hand-back is the report, not the last text"] = list(hb) == ["4096"]
    bad = [k for k, v in checks.items() if not v]
    for k, v in checks.items():
        print(("ok   " if v else "FAIL ") + k)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", help="a ~/.claude/projects/<project> directory")
    ap.add_argument("--out", help="directory for workers.tsv and figures.tsv")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    os.makedirs(a.out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(a.project, "*", "subagents", "*.jsonl")))
    wf = csv.writer(open(os.path.join(a.out, "workers.tsv"), "w"), delimiter="\t")
    ff = csv.writer(open(os.path.join(a.out, "figures.tsv"), "w"), delimiter="\t")
    wf.writerow("session agent type model nmodels effort tools via truncated report_chars figs RESULT INPUT PROMPT LINE NONE".split())
    ff.writerow("session agent figure class".split())
    for p in paths:
        meta = {}
        try:
            meta = json.load(open(p[:-6] + ".meta.json"))
        except (OSError, ValueError):
            pass
        w = read_worker(p)
        cl = classify(w)
        n = collections.Counter(cl.values())
        sess, agent = p.split(os.sep)[-3][:8], os.path.basename(p)[6:-6]
        wf.writerow([sess, agent, meta.get("agentType", "?"), w["model"], w["nmodels"], w["effort"], w["tools"], w["via"],
                     int(w["truncated"]), len(w["report"]), len(cl), n["RESULT"], n["INPUT"], n["PROMPT"], n["LINE"], n["NONE"]])
        for f, c in cl.items():
            ff.writerow([sess, agent, f, c])
    print(f"{len(paths)} worker transcripts -> {a.out}")


if __name__ == "__main__":
    main()
