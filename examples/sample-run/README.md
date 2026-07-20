# sample-run — the loop, run on the shipped examples

This directory is the actual output of running the tailor-artifacts loop on the
two example inputs (`examples/profile.yaml.example` +
`examples/targets.json.example`), so you can read a real tailored draft without
standing up an LLM. It was produced by:

```bash
cp examples/profile.yaml.example profile.yaml
cp examples/targets.json.example targets.json
python3 tailor.py emit
#   -> a judge read out/tailor_requests.json and wrote out/tailor_responses.json
#      (that judge output is committed here as tailor_responses.json). To replay
#      without an LLM, copy the committed judge output into out/ before build:
cp examples/sample-run/tailor_responses.json out/
python3 tailor.py build
python3 tailor.py critique
```

Contents:
- `tailor_responses.json` — the judge's output for both targets: for each, the
  selected proof-point keys, mirrored terms, hook, and the drafted body.
- `artifacts/bluebird-hall/email.md` — the rendered email draft (a warm-lead
  music venue), with the `<!-- DRAFT ... -->` header the tool injects.
- `artifacts/cedar-arts-council/letter.md` — the rendered letter draft (an arts
  council vendor call).
- `critique_report.md` — the deterministic gate's verdict: both drafts clean,
  `Ready for Review`.
- `rework-example.md` — the other half of the loop: a walkthrough of the gate
  catching a flawed draft (rounded anchor facts, a banned phrase, a
  mis-claimed mirrored term), flipping it to `Needs rework` and naming each
  finding — so you can see what a failed check looks like, not just a clean pass.

What to notice, reading the drafts:
- Different proof points per target — Bluebird gets the residency + turnaround
  (a listening room that cares how a night looks the morning after); Cedar adds
  the festival credential (their call wants unsupervised low-light work).
- The target's own language is mirrored ("built for listening", "First
  Thursdays"; "documentation ... for our funders and next season's marketing",
  "on schedule with minimal supervision").
- Every anchor fact is verbatim — `12-week`, `250-cap`, `72 hours`, `two
  regional festivals` — because the gate rejects a draft where any is rounded or
  reworded.
- Both stop at `Ready for Review`. Nothing is sent; a human reads and sends.

The example targets are fictional; the profile is a fictional event
photographer. These are illustrative, not real outreach.
