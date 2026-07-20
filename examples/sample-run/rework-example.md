# rework-example — the gate catching a bad draft

The other files in this directory show the happy path: two clean drafts, both
`Ready for Review`. This file shows the other half — what the deterministic
critique gate does when a judge produces a draft that violates the policy or
alters an anchor fact. It routes the draft to `Needs rework` and names each
defect, so you never review (let alone send) a draft that failed a mechanical
check.

This is illustrative and synthetic (same fictional Rowan Park / Bluebird Hall
as the rest of the sample run). To reproduce it, replace the committed
`tailor_responses.json` with the flawed judge output below before `build`.

## The flawed draft (what a bad judge run produced)

For `bluebird-hall`, the judge returned this body — four things wrong with it:

```
Subject: Photos for Bluebird Hall

I read that Bluebird Hall is a room built for listening. I am passionate
about live music photography. I shot a 12 week residency at a 250 cap
listening room, and I deliver edited sets within 72 hours so you can post
the morning after.

— Rowan Park
```

with `selected_proof_points: ["residency_2025", "turnaround"]` and
`mirrored_terms: ["listening", "First Thursdays"]`.

The defects: the banned phrase **"passionate"** (in `policy.banned_phrases`);
the anchor fact **`12-week`** rounded to "12 week" and **`250-cap`** rounded to
"250 cap" (the residency proof point's anchors, which must survive verbatim);
and a **claimed mirrored term "First Thursdays"** that never actually appears in
the body.

## What `critique` produced

`records/bluebird-hall.json` flips to `status: "Needs rework"`, and
`out/critique_report.md` names every finding:

```
## bluebird-hall — NEEDS REWORK (4 finding(s))
- [banned_phrase -> judge] policy.banned_phrases term present: 'passionate'
- [anchor_fact_missing -> judge] proof point 'residency_2025' used but its anchor fact is absent or altered: "12-week"
- [anchor_fact_missing -> judge] proof point 'residency_2025' used but its anchor fact is absent or altered: "250-cap"
- [mirrored_term_absent -> judge] claimed mirrored term not in the body: 'First Thursdays'
```

## What to notice

- **Every finding routes to `judge`** — the deterministic gate can't know
  whether a defect is the draft's fault or the data's, so it routes all findings
  to re-tailor and leaves the reroute call to the reviewer. Here all four are
  genuinely judge-level: the fixes are "drop the banned word", "write the
  anchors verbatim (`12-week`, `250-cap`)", and "either mirror `First Thursdays`
  in the body or stop claiming it". None traces upstream to the profile, so the
  recovery path is re-judge the existing `out/tailor_requests.json` + rebuild —
  no re-emit.
- **The rounded anchors are the point.** "12 week" reads fine to a human, but
  the anchor-fact check is verbatim and word-bounded, so a rounded or reworded
  number is caught mechanically every run — the failure this gate exists to
  stop.
- **Nothing shipped.** A `Needs rework` draft never reaches `Ready for Review`;
  you fix, re-judge, rebuild, and re-critique until the report is clean.
