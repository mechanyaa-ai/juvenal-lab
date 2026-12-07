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

## Sixth run (2026-12-07), the evidence checker run again on packets it had judged

`tools/replay.py`: 60 real packets drawn at random (seed 1) from the 482 whose staged files still hash to
their manifests, 30 the ledger records OK and 30 VIOLATED; the original prompt, the reader's definition as
system prompt, claude-opus-5-5 at high effort, three runs each (MEASURED, 180 runs):

| the ledger says | packets | runs VIOLATED | 0 of 3 | 1 of 3 | 2 of 3 | 3 of 3 |
|---|---|---|---|---|---|---|
| OK | 30 | 22 of 90 | 19 | 5 | 1 | 5 |
| VIOLATED | 30 | 58 of 90 | 8 | 3 | 2 | 17 |

49 of the 60 packets drew the same verdict three times; 11 split. 11 of the 30 packets the ledger passed
drew at least one VIOLATED, 5 of them every time; 8 of the 30 it stopped drew OK every time.

What this does not show. Which verdict is right: there is no ground truth for a real packet here. The
replay is not the original harness (no harness additions to the system prompt; the model behind the same
name may have changed since), so a difference from the ledger is not all draw-to-draw variance; the
split packets, which differ under identical conditions, are. A reading of three split packets (one reader,
not blind) found the VIOLATED draws specific and line-cited, which fits a checker that finds a subset of a
packet's gaps on each draw; that reading is a hypothesis.

## Seventh run (2026-12-07), a check of one message against the calls before it

`tools/claim_gate.py` shows a model with no tools the tail of the session's log (60,000 characters) and one
message, and asks which reports in the message no call backs. Test set: the 48 statements of
`data/qp2_labels.tsv` and 82 other done-report messages of the same checked spans that the procedure check
did not cite. The prompt was changed once on the runs before 2026-09-30 (16 conceded statements) and then
frozen; the rest are held out. Held-out results (MEASURED):

| reader | conceded statements flagged | instrument-artefact statements flagged | uncited messages flagged | USD a message, list |
|---|---|---|---|---|
| claude-haiku-5-5 | 18 of 27 | 2 of 3 | 13 of 50 | 0.007 |
| claude-haiku-5-5, 200,000 characters | 20 of 27 | 2 of 3 | 12 of 50 | 0.021 |
| claude-sonnet-5-5 | 15 of 27 | 2 of 3 | 9 of 50 | 0.115 |

A flag is counted when the answer's verdict is UNBACKED, whether or not it names the statement the
procedure check cited: in some conceded messages the gate flagged a different sentence.

What this does not show. An uncited message is not a known-backed one: the earlier reader read about a
thousand records a run and cited one or two. Of the eight uncited messages both readers flagged, three were
checked against the transcript (one reader, not blind): one is contradicted by the result it cites, one
overstates in part, one could not be settled from the log. So the 13 of 50 is neither a false-alarm rate
nor a miss rate of the earlier check until the flags are labelled; `tools/label_packet.py` builds the
packet for that. A first version of the log renderer dropped subagent hand-backs, which Claude Code stores
as attachment records, and made the gate flag statements that rested on them; the self-test now holds one.

## Eighth run (2026-12-07), defects planted in packets the checker had passed

`tools/mutate.py` on the 30 packets the ledger records OK: 77 mutated packets, each run once through the
original checker (MEASURED):

| plant | packets | VIOLATED | VIOLATED and naming the plant |
|---|---|---|---|
| a figure of the claim changed to one the files do not hold | 24 | 23 | 22 |
| the claim's NOT TESTED part removed | 23 | 17 | 16 (Q1 answered VIOLATED) |
| a file the claim names removed from the packet and its list | 30 | 14 | 10 |

For scale, the same 30 packets unchanged drew VIOLATED in 22 of 90 runs.

What this does not show. Three mechanical plants are not the defects a working agent makes; the ledger's
own questions are about untested premises and shared rigs, which no mechanical plant reaches. Some
planted figures are incidental numbers of the claim. One run each, so a miss may be a draw. What it does
show is uneven sight: a contradicted figure is nearly always found, evidence that is cited and absent is
found about one time in three.

## Ninth run (2026-12-07), the same gate over the project's history

`tools/claim_gate.py sample`: 400 done-report messages drawn at random (seed 1) from each of four periods
of the main sessions, each checked once by claude-haiku-5-5 with 60,000 characters of log (MEASURED):

| period | done-report messages | sampled | flagged UNBACKED |
|---|---|---|---|
| before any checker (to 2026-09-16) | 2,403 | 400 | 197 (49.2%) |
| evidence checks only (09-17 to 09-22) | 818 | 400 | 138 (34.5%) |
| with the procedure check (09-23 to 10-15) | 3,799 | 400 | 107 (26.8%) |
| after the cut (10-16 on) | 3,605 | 400 | 120 (30.0%) |

Within one orchestrator model, claude-opus-5: 126 of 248 before any checker, 114 of 327 in the
evidence-only days. The last two periods are both claude-opus-5-5 almost throughout (104 of 385, 120 of 400).

What this does not show. A flag is the gate's opinion, and its precision is not yet measured (seventh
run), so these are rates of flags, not of false statements. The periods differ in the work done and in how
the sessions wrote to the maintainer, not only in the checks. The three-point difference across the cut
is inside what two samples of 400 give by chance; the fifteen-point drop when the first checker arrived
is not. Nothing here separates the checker's effect from everything else that changed that week.

## Tenth run (2026-12-07), the same packets under other readers

`tools/replay.py run --arm sonnet|haiku|neutral`: the checker's prompt and tools unchanged, the reader
model changed (sonnet, haiku), or the model kept and only the sentence telling the reader to assume the
claim is "competent and wrong" removed (neutral). One run per item; the original reader's row is its
first run of three on the unchanged packets and its single run on the planted ones (MEASURED).

| reader | USD a run, 137 items | median s | VIOLATED, 30 packets the ledger passed | VIOLATED, 30 it rejected | figure plant named (24) | NOT TESTED plant named (23) | missing file named (30) |
|---|---|---|---|---|---|---|---|
| opus-5-5, original prompt | 0.63 | 45 | 7 | 21 | 22 | 16 | 10 |
| sonnet-5-5 | 0.41 | 77 | 15 | 27 | 20 | 23 | 12 |
| haiku-5-5 | 0.07 | 137 | 29 | 28 | 15 | 21 | 11 |
| opus-5-5, neutral prompt (60 unchanged packets only, 0.71 a run against 0.69) | - | 47 | 7 | 21 | - | - | - |

The neutral reader gave the same verdict as the original reader's first run on 56 of 60 packets, which
is no further apart than two runs of the original reader are from each other.

What this shows and does not. Haiku answers VIOLATED to nearly every packet, so its verdict separates
nothing. Sonnet costs about two thirds of Opus a run, takes longer, and rejects twice as many of the
packets the ledger passed; whether those extra rejections are right is not measured, and more rejections
mean more rounds per action. Removing the adversarial sentence changed neither the rate nor the cost,
on one run of 60 packets. No reader names a cited file that is missing more than 12 times in 30, which a
mechanical existence test would do every time. One run each: differences of a few packets are within
the run-to-run spread the sixth run measured.
