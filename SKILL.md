---
name: tailor-artifacts
description: Draft one personalized artifact (email, letter, proposal, message) per target from the user's superset profile — proof points selected per target, the target's language mirrored, anchor facts kept verbatim, a deterministic critique gate before anything is reviewed. Invoke when the user wants personalized outreach or documents, one tailored per target ("pitch these clients", "write a tailored proposal for each of these funders") — never for sending; drafts stop at Ready for Review.
---

# tailor-artifacts

Personalized artifacts, one per target, with a truth guardrail. The user keeps one
superset profile (identity, offer, proof points with anchor facts); for each
target, a judge selects the few proof points that genuinely fit, mirrors the
target's own language, and drafts the artifact in the user's voice. A
deterministic critique gate checks every draft — banned phrases, length,
personalization, anchor facts verbatim, and every used proof point present by
declared key (structural checks, not prose-level truthfulness — see rule 5).
Nothing is ever sent; a human reviews and sends.

## When to use
- Per-recipient outreach where each message must be specific to its recipient
  (clients, funders, venues, outlets, investors) — not mail-merge with a name token.
- Tailored documents per recipient: proposals, cover notes, pitch letters.
- NOT for: sending anything (no channel integration by design), artifacts
  whose claims can't be grounded in a profile proof point, or screening
  incoming documents (that's `docket-llm` / `blind-review`).

## The rules (contract)
1. `records/{target_id}.json` is the source of state per target: profile and
   context hashes, the proof points and mirrored terms used, critique
   findings, status, and history across rebuilds.
2. Dedup: `emit` skips targets with an existing record (`--retailor` to redo;
   a redo appends the prior build to `history`).
3. Human gate: a draft's terminal status is `Ready for Review`. The skill
   never sends, schedules, or commits the user to anything — drafts must not
   contain invented availability, prices, or dates.
4. All tuning lives in `profile.yaml` (proof points, anchor facts, voice,
   banned phrases, length cap) — the profile is the user's truth, encoded.
5. **The truth guardrail, precisely:** build rejects any response whose
   declared proof-point keys don't exist in the profile, and the critique
   gate verifies each used point's anchor facts appear VERBATIM (checked
   against the policy/anchors FROZEN into the record at build — editing the
   profile later never silently flips a verdict). Full prose-level
   traceability is the judge's instruction, backstopped by your Phase-4
   review — the gate enforces the checkable part. Reliability here comes
   from this gate, not run-averaging: generative drafts can't be averaged.

## What you (Claude) do when invoked
The user brings whatever they have — "pitch these five venues", a CSV of
leads, a folder of RFPs. You run every step; the user's calls are the profile
at intake and the review at the end.

**Phase 0 — intake:**
- No `profile.yaml` yet? Build it WITH the user: interview for proof points
  ("what have you done that a target would care about — with the numbers?"),
  draft the file from `examples/profile.yaml.example`, and confirm. Anchor
  facts are the user's real numbers — never invent or round them.
- Build `targets.json` from whatever form the targets arrive in; each needs a
  real `context` (paste, or a .txt/.md `context_file`) — refuse to tailor to
  a target that's just a name, and say why (the hook needs material).
- `pip install -r requirements.txt` once if missing (just pyyaml).

**The loop (you run all of it):**
```bash
# 1. emit — dedup vs records/, write the self-describing worklist
python3 tailor.py emit

# 2. JUDGE — YOU are the judge, and tailoring is INFORMED work (unlike
#    blind-review): read out/tailor_requests.json, follow its embedded
#    instructions, write out/tailor_responses.json. For large batches, fan
#    out subagents over slices — each subagent writes its OWN
#    out/tailor_responses_<k>.json; build merges all tailor_responses*.json
#    (a duplicate id keeps the first file's answer, loudly).

# 3. build — validate (unknown proof-point keys are REJECTED), render
#    artifacts/<id>/<channel>.md, write records with the policy/anchors frozen in
python3 tailor.py build

# 4. critique — the deterministic gate; loop fix -> re-judge -> rebuild until clean
python3 tailor.py critique
```
Two rework-recovery paths, depending on where the defect traces: a judge-level
fix (the draft is wrong but the profile is right) means re-judge the existing
`out/tailor_requests.json` + rebuild — no re-emit; a profile-level fix (the
profile data was missing/wrong) means edit `profile.yaml`, then re-emit with
`emit --retailor` to regenerate the worklist before re-judging.

**Phase 4 — hand off for review (in chat):**
Present each clean draft with its hook, selected proof points, and mirrored
terms. The gate's findings all say `route: judge`; YOUR job while reviewing
is to reroute any whose cause traces upstream — a fact the profile doesn't
actually contain → fix the profile; a rule producing false rework → raise it
with the user as a policy change. The user edits/approves and SENDS THEMSELVES.
Optionally run each draft through the `blind-review` skill (cold-reader pass)
before handing it over — the two compose.

## Principles (standing instructions to the judge — generic)
- Select, don't dump: 2-4 proof points that serve THIS target; omitting a
  strong-but-irrelevant point is correct.
- Mirror the target's exact language wherever the profile truthfully supports
  it; inflections count.
- Truth guardrail both ways: never fabricate; never under-sell a point that
  genuinely fits. Anchor facts verbatim, always.
- The hook must be something a template could not contain — a specific fact
  from the target's own context, in the first sentence or two.
- Grounded voice: no superlatives, no flattery, nothing from banned_phrases.
