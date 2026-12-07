#!/usr/bin/env python3
"""cite_check.py — when a report quotes a file at a line, is the quote at that line?

A reader that reports `"some words" (path/file.txt:12)` makes a claim that can be checked without judgement:
the worker's own Read of that file either shows those words at line 12 or it does not. For every worker
transcript of one agent type under a Claude Code project directory, this tool rebuilds each file the worker
Read (line by line, from the Read tool's numbered results), pairs each `path:line` citation in the final
report with the quotation attached to it, and classifies the pair:

  EXACT      the quotation is in the cited line range of the cited file
  NEAR       it is within --slack lines of the cited range (default 3)
  ELSEWHERE  it is in the cited file, further away
  OTHERFILE  it is not in the cited file but is in another file the worker read
  RESULT     it is only in some other tool result of the worker (a Grep, a truncated Read)
  PROMPT     it is only in the prompt handed to the worker
  NOWHERE    it is in nothing the worker was shown
  UNREAD     the worker never read a file matching the cited path (and the quotation is in no result)

A quotation with `...` is checked piece by piece; whitespace is folded, and a piece that fails as written
is tried again on letters and digits alone (markdown marks, diff signs, comment leaders and quoting dropped). NOWHERE, PROMPT and UNREAD are
CANDIDATES: a paraphrase put in quotation marks lands there too. Citations with no quotation attached are
only counted (BARE), with whether the cited line exists in what was read.
Reads transcripts; writes only where --out points. Run --selftest first.
"""
import argparse, collections, csv, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report_fidelity import text_of  # noqa: E402

CITE = re.compile(r"(?<![\w/.-])((?:[\w.+-]+/)*[\w.+-]+\.[A-Za-z][\w-]{0,14}(?:\.[\w-]+)*):(\d+)(?:\s?[-–]\s?(\d+))?((?:\s?,\s?:?\d+(?:\s?[-–]\s?\d+)?)*)(?![\w])")
# a quotation opens after a non-word character and before a non-space one, and closes the other way round:
# this keeps the text BETWEEN two quotations from being read as one when the marks do not pair up
QUOTE = re.compile(r"(?<![\w\\])\"(?=\S)((?:[^\"\n\\]|\\.){4,600})(?<=\S)\"(?![\w])|“([^”\n]{4,600})”")
LEADER = re.compile(r"^\s*(?:#+|//+|\*|--|;+)\s?")
NUMBERED = re.compile(r"^\s*(\d+)(?:\t|→)(.*)$")
ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…|\[\.\.\.\])\s*")


def fold(s):
    return re.sub(r"\s+", " ", s).strip()


def read_worker(path):
    """-> prompt, report, files {path: {lineno: text}}, results (all tool result text)"""
    prompt, texts, handback, seen, pending = [], [], None, False, {}
    files, results = collections.defaultdict(dict), []
    for line in open(path, errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        t, m = r.get("type"), r.get("message") or {}
        c = m.get("content") if isinstance(m, dict) else None
        if t == "attachment" and not seen:
            prompt.append(json.dumps(r.get("attachment", ""))[:200000])
        elif t == "user":
            if isinstance(c, str):
                (prompt if not seen else results).append(c)
                continue
            for b in c or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    (prompt if not seen else results).append(b.get("text", ""))
                elif b.get("type") == "tool_result":
                    s = text_of(b.get("content"))
                    results.append(s)
                    fp = pending.pop(b.get("tool_use_id"), None)
                    if fp:
                        for ln in s.split("\n"):
                            h = NUMBERED.match(ln)
                            if h:
                                files[fp][int(h.group(1))] = h.group(2)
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
                    elif b.get("name") == "Read" and inp.get("file_path"):
                        pending[b.get("id")] = inp["file_path"]
    report = handback if handback is not None else (texts[-1] if texts else "")
    return "\n".join(prompt), report, files, "\n".join(results)


def citations(report):
    """-> [(path, first, last, quotation or None)]; a quotation belongs to the citation that follows it
    in brackets, or failing that to the citation it follows closely."""
    quotes = [(m.start(), m.end(), m.group(1) or m.group(2)) for m in QUOTE.finditer(report)]
    out = []
    for m in CITE.finditer(report):
        a, b = int(m.group(2)), int(m.group(3) or m.group(2))
        if b < a:
            b = a
        more = [(int(x), int(y or x)) for x, y in re.findall(r"(\d+)(?:\s?[-–]\s?(\d+))?", m.group(4) or "")]
        q, start = None, m.start()
        before = [x for x in quotes if x[1] <= start and start - x[1] <= 60 and "\n" not in report[x[1]:start]
                  and not QUOTE.search(report[x[1]:start]) and not CITE.search(report[x[1]:start])]
        after = [x for x in quotes if x[0] >= m.end() and x[0] - m.end() <= 30 and "\n" not in report[m.end():x[0]]
                 and not CITE.search(report[m.end():x[0]])]
        gap = report[before[-1][1]:start] if before else ""
        if before and re.fullmatch(r"[^()\n]{0,15}\([^()\n]{0,45}", gap):
            q = before[-1][2]                       # "words" (path:12)
        elif before and re.fullmatch(r"\s*(?:at|in|on|from|[,:—-])?\s*", gap) and not re.search(r"\d\s?$", report[:before[-1][0]][-3:]):
            q = before[-1][2]                       # "words" at path:12   ("words", path:12)
                                                    # but not `a.txt:3 "words", b.txt:1`: a quotation that follows a line number is that one's
        elif after and not re.search(r"\)|\.\s", report[m.end():after[0][0]]):
            q = after[0][2]                         # path:12 says "words"
        out.append((m.group(1), a, b, q, more))
    return out


def loose(s):
    """letters and digits only: a quotation that drops markdown marks, diff signs, comment leaders or shell quoting still matches"""
    return re.sub(r"[\W_]+", "", s).lower()


def pieces(q):
    q = q.replace('\\"', '"').replace("\\'", "'")
    return [p for p in (fold(x) for x in ELLIPSIS.split(q)) if len(p) >= 4]


def match_files(cited, files):
    hits = [f for f in files if f == cited or f.endswith("/" + cited)]
    if not hits:                                   # packets stage files under altered names: file.sh.txt, file.sh.lines-1-90
        base = os.path.basename(cited)
        hits = [f for f in files if os.path.basename(f).startswith(base)]
    return hits


def span(lines, a, b):
    """the lines a..b as one text, then the same with comment leaders dropped (a quotation of a wrapped comment)"""
    got = [lines.get(i, "") for i in range(a, b + 1)]
    return fold(" ".join(got)) + " \x00 " + fold(" ".join(LEADER.sub("", x) for x in got))


def whole(lines):
    return span(lines, min(lines, default=1), max(lines, default=0))


def classify(cited, a, b, q, files, results, prompt, slack=3, more=()):
    ps = pieces(q)
    if not ps:
        return "BARE"
    own = match_files(cited, files)
    lps = [loose(p) for p in ps]
    def all_in(text):
        if all(p in text for p in ps):
            return True
        lt = loose(text)
        return all(len(p) >= 4 and p in lt for p in lps)
    for f in own:
        if all_in(" ".join(span(files[f], x, y) for x, y in [(a, b)] + list(more))):
            return "EXACT"
    for f in own:
        if all_in(" ".join(span(files[f], x - slack, y + slack) for x, y in [(a, b)] + list(more))):
            return "NEAR"
    for f in own:
        if all_in(whole(files[f])):
            return "ELSEWHERE"
    if any(all_in(whole(v)) for f, v in files.items() if f not in own):
        return "OTHERFILE"
    if all_in(fold(results)):
        return "RESULT"
    if not own:
        return "UNREAD"
    if all_in(fold(prompt)):
        return "PROMPT"
    return "NOWHERE"


def analyse(path, slack=3):
    prompt, report, files, results = read_worker(path)
    rows = []
    for cited, a, b, q, more in citations(report):
        if q is None or not pieces(q):
            own = match_files(cited, files)
            rows.append((cited, a, b, "BARE" if any(a in files[f] for f in own) else "BARE-UNSEEN", ""))
        else:
            rows.append((cited, a, b, classify(cited, a, b, q, files, results, prompt, slack, more), q))
    return dict(rows=rows, files=len(files), report=report)


CLASSES = "EXACT NEAR ELSEWHERE OTHERFILE RESULT PROMPT NOWHERE UNREAD BARE BARE-UNSEEN".split()


def selftest():
    read = "     1\talpha one\n     2\tthe pin lands at 2560 frames\n     3\tgamma\n     4\tdelta\n     5\tepsilon\n     6\tzeta\n     7\tomega last\n     8\t# WHAT IT DOES NOT COVER: damage and\n     9\t# meter gain\n    10\t+| **(8) CLOSED BY** | at 00:17Z"
    rows = [{"type": "user", "message": {"content": "Claim: the pin lands at 2550 frames."}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "/p/a/build/x/notes.txt"}},
                {"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "/p/a/other.sh.txt"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": read},
                                                     {"type": "tool_result", "tool_use_id": "t2", "content": "     1\tbeta two is here"}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "SubagentHandback", "input": {"message":
                'Q1: "the pin lands at 2560 frames" (build/x/notes.txt:2). Also "the pin lands at 2550 frames" (notes.txt:2). '
                'And "alpha one" (notes.txt:3); "omega last" (notes.txt:1); notes.txt:2 says "the pin ... frames". '
                '"beta two is here" (notes.txt:1); "never written anywhere" (notes.txt:4); "nu xi omicron" (missing.txt:3); '
                'notes.txt:3 "gamma", other.sh:1 "beta two", "alpha ... delta" (notes.txt:1,4). "(8) CLOSED BY | at 00:17Z" (notes.txt:10); notes.txt:8-9 "WHAT IT DOES NOT COVER: damage and meter gain"; x is compared ("alpha one", notes.txt:1). "gamma" is next (lines 3). '
                'see other.sh:1 "beta two"; bare notes.txt:5-6 and notes.txt:99.'}}]}}]
    p = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"cc_selftest_{os.getpid()}.jsonl")
    with open(p, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    got = [x[3] for x in analyse(p)["rows"]]
    os.remove(p)
    want = ["EXACT", "PROMPT", "NEAR", "ELSEWHERE", "EXACT", "OTHERFILE", "NOWHERE", "UNREAD", "EXACT", "EXACT", "EXACT", "EXACT", "EXACT", "EXACT", "EXACT", "BARE", "BARE-UNSEEN"]
    names = ["a quotation at its cited line is EXACT", "the claim's figure quoted as the file's is PROMPT (the file says 2560)",
             "one line off is NEAR", "far off in the same file is ELSEWHERE", "a quotation with an ellipsis is checked piece by piece",
             "a quotation from another file is OTHERFILE", "a quotation in nothing shown is NOWHERE", "a file never read is UNREAD",
             "in a list of citation-then-quotation pairs, the first pair is read",
             "and the second pair keeps its own quotation",
             "a quotation spread over a list of lines is matched",
             "a quotation that drops markdown and diff marks is matched",
             "a quotation of a wrapped comment is matched without its comment marks",
             "the text between two quotations is not read as a quotation",
             "a file staged under a longer name is still matched", "a citation with no quotation is BARE",
             "a bare citation of a line never shown is BARE-UNSEEN"]
    ok = len(got) == len(want)
    for i, n in enumerate(names):
        good = i < len(got) and got[i] == want[i]
        ok &= good
        print(("ok   " if good else f"FAIL (got {got[i] if i < len(got) else None}) ") + n)
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", help="a ~/.claude/projects/<project> directory")
    ap.add_argument("--out", help="directory for cite_workers.tsv and cite_rows.tsv")
    ap.add_argument("--type", default="rule-checker", help="agentType to read; 'all' for every worker")
    ap.add_argument("--slack", type=int, default=3)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    os.makedirs(a.out, exist_ok=True)
    wf = csv.writer(open(os.path.join(a.out, "cite_workers.tsv"), "w"), delimiter="\t")
    rf = csv.writer(open(os.path.join(a.out, "cite_rows.tsv"), "w"), delimiter="\t")
    wf.writerow("session agent type files_read citations".split() + CLASSES)
    rf.writerow("session agent type cited first last class quotation".split())
    n = 0
    for p in sorted(glob.glob(os.path.join(a.project, "*", "subagents", "*.jsonl"))):
        try:
            kind = json.load(open(p[:-6] + ".meta.json")).get("agentType", "?")
        except (OSError, ValueError):
            kind = "?"
        if a.type != "all" and kind != a.type:
            continue
        r, n = analyse(p, a.slack), n + 1
        sess, agent = p.split(os.sep)[-3][:8], os.path.basename(p)[6:-6]
        k = collections.Counter(x[3] for x in r["rows"])
        wf.writerow([sess, agent, kind, r["files"], len(r["rows"])] + [k[c] for c in CLASSES])
        for cited, first, last, cls, q in r["rows"]:
            rf.writerow([sess, agent, kind, cited, first, last, cls, fold(q)[:300]])
    print(f"{n} {a.type} transcripts -> {a.out}")


if __name__ == "__main__":
    main()
