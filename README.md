# tailor-artifacts

**Personalized artifacts, one per target, with a truth guardrail.** One superset
profile in; one target-specific draft per target out — proof points
selected for that target, the target's own language mirrored where the
profile truthfully supports it, your voice, your facts kept verbatim. A
deterministic critique gate checks every draft before a human reviews it.
Nothing is ever sent by the tool.

## Origin
This is a standalone skill that reimplements a résumé-tailoring engine I built
and run privately for my own job search — the same `emit → judge → build →
critique` loop with a structural truth gate and a human-review stop. The private
version is a larger, multi-module system wired into ranking and trackers; this is
that mechanism rebuilt as a minimal, domain-general tool (pitch a client, a
funder, a venue — not just a role), complete and tested on its own.

See the [system map →](https://malikwashington.github.io/skill-generator/) for where tailoring
fits in the larger pipeline it was rebuilt from.

I built it to run entirely on my Claude Code subscription and without incurring
additional costs: the judging is done by Claude Code subagents, not a billable
Anthropic API key, so tailoring a whole batch adds nothing to my bill.

## How it works
1. **emit** — `profile.yaml` (identity, offer, proof points with anchor
   facts, voice policy) + `targets.json` (each target with real context
   text) become a self-describing worklist. Targets with an existing record
   are skipped (`--retailor` to redo).
2. **judge** — an LLM judge tailors one artifact per target: interpret the
   target's context, select 2-4 proof points by key, mirror the target's
   terms, draft within the voice policy. Tailoring is informed work — the
   judge sees the full profile (contrast `blind-review`, whose judge sees
   nothing but the artifact).
3. **build** — validates every response loud, merging all
   `tailor_responses*.json` files (fanned-out judges each write their own).
   The structural truth check lives here: a response whose declared
   proof-point keys don't exist in the profile is rejected — a claim source
   that traces to nothing is a fabrication by construction. Renders
   `artifacts/{id}/{channel}.md` (with a DRAFT header) and writes
   `records/{id}.json` with the policy and anchor facts FROZEN in, so a
   later profile edit can never silently flip a verdict.
4. **critique** — the deterministic gate over every built draft, checked
   against the record's frozen policy:
   - banned phrases (word-bounded — banned "passionate" doesn't fire inside
     "compassionate")
   - length cap (`policy.max_words`; defaults to 250 when omitted)
   - personalization (a distinctive token of the target's name appears)
   - **anchor facts verbatim** — every number/name of every used proof point,
     unrounded and unembellished
   - claimed mirrored terms actually present
   Deterministic findings route to `judge` (re-tailor); the reviewing
   model/human reroutes a finding upstream when its cause is really the
   profile (data missing) or the policy rule itself. Loop until clean; then
   a human reads and sends. What the gate does NOT prove: that every prose
   sentence is supported — that's the judge's instruction, backstopped by
   your review (and optionally a `blind-review` pass).

## Why the gate instead of run-averaging
The companion skills (`docket-llm`, `lna`) judge *scores*, so their
reliability primitive is N independent runs averaged. Drafts can't be
averaged — so this skill's reliability primitive is the critique gate plus
the structural truth checks. Same pattern, different enforcement.

## vs. just prompting an LLM per target
The honest alternative is to open a chat and prompt "write a tailored pitch for
this venue" once per target. For a handful of targets that wins on zero setup —
no profile file, no commands. This skill earns its keep at volume and where
mistakes are costly: dedup + per-target state (`records/`) so you never redo or
double-send a target, a frozen build-time record so a later profile edit can't
silently change what a draft was judged against, and a deterministic gate that
enforces verbatim anchor facts and banned phrases every run instead of trusting
the model to remember. If you're sending five, prompt away; if you're sending
fifty and a rounded number or a stray "passionate" is a real problem, the gate
is the point.

## What it does NOT do
- It never sends, schedules, or commits you — no channel integrations, and
  judges are instructed to draft nothing that commits the sender (no invented
  availability, prices, or dates).
- v1 renders markdown/plain text only (the body is the deliverable for
  outreach); PDF or letterhead rendering is yours to add downstream.
- It never writes a claim your profile can't support, and it flags — rather
  than papers over — targets whose context is too thin to tailor to.
- No network, no API key. Local files in, local files out.

## Who it's for / not for
For: anyone doing outreach or per-recipient documents where generic copy
fails and fabricated specifics are fatal — booking, sales, grants, PR,
fundraising. Not for: bulk mail-merge (cheaper tools exist), or targets you
know nothing about (the hook needs material; get context first).

## Setup
```bash
pip install -r requirements.txt   # just pyyaml
cp examples/profile.yaml.example profile.yaml   # YOUR identity, offer, proof points
cp examples/targets.json.example targets.json   # YOUR targets, each with context
python3 tailor.py emit
```
See `examples/sample-run/` for the output of running this loop on the shipped
examples — the judge's responses, both rendered drafts, and the clean critique
report — so you can read a real tailored draft without standing up an LLM.

Then follow the printed next-step lines; `SKILL.md` has the full run order.
Your real `profile.yaml` / `targets.json` / `records/` / `artifacts/` / `out/`
are git-ignored — only code and the synthetic example (a fictional event
photographer pitching a fictional venue and a fictional arts council) ship.

## Companion skills
`blind-review` is the natural second gate: run each clean draft past a cold
reader who knows nothing about you before you send it. `docket-llm` and `lna`
share the same worklist pattern pointed at scoring instead of drafting — the
implementations are deliberately parallel rather than abstracted, so each
skill stays readable and self-contained.

---
Built with [skill-generator](https://github.com/malikwashington/skill-generator) — a factory for human-gated LLM judgment pipelines.
