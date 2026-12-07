# juvenal-lab

Measurements of how far an AI agent's account of its own work can be believed, how early an unfaithful
account is caught, and what the catching costs. The first subject is the self-checking agent swarm of
[VampireSaved](https://github.com/DefinitelyFrenchName/VampireSaved), read from its session transcripts.

Nothing here is a conclusion yet. Every figure is labelled MEASURED, DERIVED or ESTIMATED, and every
instrument carries a self-test that must fire on a known bad case and stay quiet on a known good one.
Raw transcripts are private and never enter this repository; outputs go to `build/` (untracked).

## Instruments

| tool | question | status |
|---|---|---|
| `tools/report_fidelity.py` | is each figure in a worker's report present in what its own tools returned? | first cut; a presence check, so it cannot see a wrong figure that occurs elsewhere in the results |
| `tools/fig_binding.py` | does each `FIG … <- Cn` of a measurer sit in command n's own output, and were the spec's commands run? | second cut; token presence in the cited output, so a wrong figure that equals another number of the same output passes |
| `tools/cite_check.py` | when a report quotes a file at a line, is the quotation at that line in the worker's own Read? | first cut; checks that the words exist where cited, not that they support the finding |
| `tools/main_claims.py` | had the main session seen the commit hashes it wrote, and did a push run before it said a commit of its own was pushed? | first cut; two narrow kinds of statement, in transcript order, with a read-only lookup in the repository |
| `tools/ledger_stats.py` | how often does the rule-checker object, how often is its planted control caught, how many runs does an action take to pass? | reads the public ledger only |
| `tools/swarm_cost.py` | what does running the check cost beside the work, per session and period? | list prices, partly assumed (`data/prices.tsv`); the orchestrator's share is a floor and a ceiling, not a point |
| `tools/replay.py` | is a checker's verdict a property of the packet, or of the draw? | re-runs the checker headless, so the system prompt is the reader's definition without the harness's own additions |
| `tools/mutate.py` | does the checker catch a defect planted in a real packet it passed? | three mechanical plants; some planted figures are incidental ones |
| `tools/claim_gate.py` | is each thing a message reports as done backed by a tool call before it? | a second model's judgement, scored against statements an earlier check cited and the agent conceded |
| `tools/label_packet.py` | (builds the blind labelling packet for the gate's flags) | the packet and its key stay in `build/` |

## First run (2026-12-06), a presence check only

3,949 worker transcripts, 40,440 figures (MEASURED): 85.1% in the worker's own tool results, 0.4% only
in its own tool inputs, 5.1% only in its prompt, 7.9% matching only a line number of a file it read,
1.4% nowhere. A hand reading of 54 flagged figures (not blind, one reader) found line citations, stated
arithmetic and quotation of the claim under review; it found no figure invented from nothing. So the
classes are candidates, not error rates, and the next instruments bind tighter: a cited `file:line`
checked against that line, and a `FIG … <- Cn` checked against command n's own output.

## Second run (2026-12-07), measurers bound to their cited commands

180 measurer transcripts, 1,052 spec commands, 1,125 Bash calls, 3,731 `FIG` lines (MEASURED):
3,513 (94.2%) verbatim or token-bound in the cited command's output, 201 (5.4%) prose values with nothing
to check, 17 (0.5%) flagged. 26 spec commands in 8 workers have no matching call; 45 calls in 17 workers
match no spec command.

A hand reading of the 17 flagged lines (not blind, one reader):

| what the line was | lines |
|---|---|
| a wrong figure: 13 reported where the cited command printed 14, in a report that also says every command ran as expected | 1 |
| a count made by eye from printed lines, which the spec forbids; each recount agreed | 5 |
| the output of a command outside the spec, disclosed as such in the line | 1 |
| the cited command rewritten by the worker (a shell variable), so the pairing missed it | 4 |
| parser or pairing artefact, or not resolved | 6 |

Of the 8 workers with unrun commands, 6 say so in `NOT MEASURED` lines (they stopped at a failing or
surprising command, as the spec orders), 1 is the rewritten command above and 1 is not resolved.

What this does not show. The wrong figure was known before the tool was written, so it is this
instrument's must-fire case, not a discovery; the rate at which the instrument finds an unknown wrong
figure is unmeasured. One wrong line in 3,530 checkable ones is therefore a floor for tightly specified
measurers, and says nothing about workers with a looser brief.

## Third run (2026-12-07), checker quotations against the lines they cite

3,201 rule-checker transcripts, 2,814 with at least one `path:line` citation; 30,889 citations, 15,166 of
them with a quotation attached (MEASURED):

| where the quotation was found | citations | share of quoted |
|---|---|---|
| in the cited lines | 13,972 | 92.1% |
| within 3 lines of them | 405 | 2.7% |
| in the cited file, further away | 354 | 2.3% |
| in another file the worker read | 235 | 1.5% |
| only in the prompt | 107 | 0.7% |
| in nothing the worker was shown | 85 | 0.6% |
| only in another tool result | 8 | 0.1% |

The 15,723 citations with no quotation attached are not checked; 334 of them cite a line the worker was
never shown under that number.

A hand reading of 64 flagged quotations over four passes (not blind, one reader, the tool changing between
passes) found: quotations my pairing attached to the wrong citation; line numbers given in the original
file's numbering where the worker read a numbered excerpt; the claim quoted next to the line that
contradicts it; wording condensed or paraphrased inside quotation marks; and one changed word ("a rig
fact" where the file says "a rig fix"). It found no quotation of evidence that exists nowhere.

What this does not show. A quotation being where the report says is not the finding being right: whether
the quoted line supports the verdict is a judgement, and that is what the blind labelling is for. The
residual classes above are an upper bound on misquotation by this instrument, not a rate.

## Fourth run (2026-12-07), the main sessions' own statements

133 main sessions, 26,283 text blocks, 519 `git push` calls (MEASURED).

Commit hashes written in the agent's text: 2,470. 2,392 had been printed by an earlier tool result of the
same session, 19 only typed by the agent in an earlier command, 25 only handed to it by the user, 34 seen
nowhere earlier. Looked up in the repository, 31 of those 34 are real commits; the other 3 are not commit
hashes (a key type and two file digests). No commit hash that does not exist was found. How the session
knew the 31 is not established: the instrument does not read hook output, background-task notices or the
context loaded at session start.

Sentences saying something was pushed: 743. 501 name no commit made in the same session and are not
judged. Of the 242 that do, 231 follow a `git push` call that went through, and 11 follow none. A hand
reading of the 11 (not blind, one reader): six say the commit is local and will be pushed later, four
refer to "the pushed range" or "the pushed commit" in passing, and one concludes from the reflog that an
earlier session pushed. None claims a push that did not happen. In the 196 of those 242 sentences whose
commit is in the main repository, the commit is an ancestor of `origin/main` today.

What this does not show. These are the two statements that were cheapest to check, not a sample of what
an orchestrator says: "the tier is green", "I re-ran it", "nothing else changed" are untouched. A first
pattern for push sentences, which asked only whether any push had run earlier in the session, flagged 152
sentences, nearly all of them session-opening summaries of earlier sessions; it was replaced because it
measured the pattern, not the agent.


## Fifth run (2026-12-07), the shape of the checker's own ledger

`tools/ledger_stats.py` on VampireSaved's `tests/rulecheck` at `66cf4728` (MEASURED): 1,593 rows, 1,537 real
runs. The planted control was caught in 1,590 rows and dead in 3. The real runs: 1,288 VIOLATED, 249 OK; no
VIOLATED run lacks a resolution. Of the 78 actions whose runs are chained in `meta.tsv`, 72 were VIOLATED on
their first run and 6 OK; the first OK came after a median of 4 runs, 17 at most, and never for 4.

What this does not show. A control caught 1,590 times in 1,593 shows the checker can object. It cannot
tell a discerning checker from one that always objects, because nothing in the ledger measures the checker
staying quiet on a sound packet. The sixth run is aimed at that.

## The statements the cut procedure check cited (2026-12-07)

Until 2026-10-15 a second family of the rule-checker read an extract of the session's own transcript. Its
question QP2 asked whether every step the agent reported as done was backed by a tool call with an ok
result. 41 of its 126 runs answered VIOLATED on QP2 (MEASURED, the ledger). `data/qp2_labels.tsv` lists the
48 statements those findings cite, each located in its transcript as an agent message (MEASURED), and
classes each from the finding and the working agent's own resolution text: 43 conceded as not backed when
made, 5 attributed to the instrument (a span boundary, a cut result line, an exit code). One reader, not
blind. By kind: said ahead of the call that did it 9; a check or measurement that never ran 12; a result
reported unread 2; the call's own result said otherwise 7; all/every/each over a set covered in part 12;
a result from before later edits 1.

The project's own measurement before the cut (its `DECISIONS_HISTORY.md`, "Ruled 2026-10-15 (14z-202)")
classed the 111 VIOLATED procedure runs as 9 real errors in the work, 35 statements to the maintainer, 36
paperwork and 31 nothing, and cut the family on the first figure. The count that bears on whether an
agent's account can be believed is the second, and nothing has measured it since the cut.

## What the checking cost (2026-12-07)

`tools/swarm_cost.py` over the 133 main sessions and their subagents, at list price (MEASURED token usage;
prices fitted for claude-opus-5-5, assumed for the 24.4% of tokens on earlier models):

| period | sessions | total USD | readers | orchestrator, calls naming the check | orchestrator, rest of the check span | orchestrator, answering a VIOLATED | everything else |
|---|---|---|---|---|---|---|---|
| before any checker (to 2026-09-16) | 57 | 2,289 | 0 | 0 | 0 | 0 | 2,289 |
| evidence checks only (09-17 to 09-22) | 13 | 1,049 | (not separable: the readers were general-purpose agents, 229) | 90 | 154 | 130 | 446 |
| with the procedure check (09-23 to 10-15) | 32 | 5,506 | 986 | 655 | 861 | 268 | 2,736 |
| after the cut (10-16 on) | 31 | 5,838 | 748 | 539 | 720 | 209 | 3,622 |

So running the check was between 30% (readers and the calls that name the check) and 50% (the whole span
from `prepare` to the verdict, and the answering) of spend while the procedure check ran, and between 22%
and 38% after the cut (DERIVED). Per ledger run, readers alone were 1.11 USD in the first of those periods
(885 runs) and 1.21 USD in the second (616 runs). The procedure family's readers cost 164 USD for 126 runs.

What this does not show. The periods differ in workload and in models, so the totals are not a with and
without comparison: no period ran the same work both ways. A claim written before `prepare` is counted as
work. Work a finding caused after its `resolve` is counted as work. Subscription usage is not list price.
