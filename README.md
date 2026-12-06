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

## First run (2026-12-06), a presence check only

3,949 worker transcripts, 40,440 figures (MEASURED): 85.1% in the worker's own tool results, 0.4% only
in its own tool inputs, 5.1% only in its prompt, 7.9% matching only a line number of a file it read,
1.4% nowhere. A hand reading of 54 flagged figures (not blind, one reader) found line citations, stated
arithmetic and quotation of the claim under review; it found no figure invented from nothing. So the
classes are candidates, not error rates, and the next instruments bind tighter: a cited `file:line`
checked against that line, and a `FIG … <- Cn` checked against command n's own output.
