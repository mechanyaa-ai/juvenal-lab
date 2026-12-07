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

