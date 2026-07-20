#!/usr/bin/env python3
"""Offline tests for tailor.py — canned fixtures, no network, no API key.
Run: python3 test_tailor.py"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tailor  # noqa: E402

PASS = 0


def ok(cond, label):
    global PASS
    assert cond, label
    PASS += 1
    print(f"  ok - {label}")


PROFILE = """\
identity:
  name: "Rowan Park"
  email: "rowan@example.com"
offer: "Event photography with fast turnaround."
proof_points:
  - key: residency
    text: "Shot a 12-week residency at a 250-cap room."
    anchor_facts: ["12-week", "250-cap"]
  - key: turnaround
    text: "Edited sets within 72 hours."
    anchor_facts: ["72 hours"]
policy:
  voice: "plain"
  banned_phrases: ["passionate", "world-class"]
  max_words: 120
"""

TARGETS = {"targets": [
    {"id": "t1", "name": "Bluebird Hall", "channel": "email",
     "context": "A 300-cap listening room that posts uncredited phone photos."}]}


def resp(body=None, spp=None, mirrored=None):
    return {"headline": "h", "hook": "their uncredited phone photos",
            "rationale": "fits",
            "artifact_body": body if body is not None else (
                "Subject: photos for Bluebird Hall\n\nI saw Bluebird Hall's "
                "listening-room framing. I shot a 12-week residency at a "
                "250-cap room and deliver edited sets within 72 hours."),
            "selected_proof_points": spp if spp is not None else ["residency", "turnaround"],
            "mirrored_terms": mirrored if mirrored is not None else ["listening"]}


@contextlib.contextmanager
def sandbox():
    d = tempfile.mkdtemp(prefix="tailor-test-")
    old = os.getcwd()
    os.chdir(d)
    try:
        yield d
    finally:
        os.chdir(old)
        shutil.rmtree(d, ignore_errors=True)


def write(path, content):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content if isinstance(content, str) else json.dumps(content))


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = tailor.main(argv)
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue(), err.getvalue()


def test_input_validation():
    print("input validation")
    with sandbox():
        write("targets.json", TARGETS)
        # colon-trap offer
        write("profile.yaml", PROFILE.replace('"Event photography with fast turnaround."',
                                              "\n  note: nested"))
        code, _, err = run_main(["emit"])
        ok(code != 0 and "mapping" in err, "dict offer trap fails loud")
        # duplicate proof point keys
        write("profile.yaml", PROFILE.replace("key: turnaround", "key: residency"))
        code, _, err = run_main(["emit"])
        ok(code != 0 and "duplicate" in err, "duplicate proof keys fail loud")
        write("profile.yaml", PROFILE)
        # unsafe target id
        write("targets.json", {"targets": [{"id": "../x", "name": "N", "context": "c"}]})
        code, _, err = run_main(["emit"])
        ok(code != 0 and "folder names" in err, "unsafe target id rejected")
        # target with no context
        write("targets.json", {"targets": [{"id": "t1", "name": "N"}]})
        code, _, err = run_main(["emit"])
        ok(code != 0 and "context" in err, "context-less target refused with reason")
        # bad channel
        write("targets.json", {"targets": [{"id": "t1", "name": "N", "context": "c",
                                            "channel": "skywriting"}]})
        code, _, err = run_main(["emit"])
        ok(code != 0 and "channel" in err, "unknown channel rejected")


def test_emit_and_dedup():
    print("emit + dedup")
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        code, _, _ = run_main(["emit"])
        ok(code == 0, "emit succeeds")
        wl = json.load(open("out/tailor_requests.json"))
        ok("instructions" in wl and "response_schema" in wl
           and "proof_points" in wl["profile"], "worklist is self-describing")
        write("records/t1.json", {"target_id": "t1"})
        code, _, err = run_main(["emit"])
        ok(code != 0 and "nothing to emit" in err, "full dedup fails loud")
        code, _, _ = run_main(["emit", "--retailor"])
        ok(code == 0, "--retailor includes existing")


def test_build_validation_and_truth_guardrail():
    print("build validation + structural truth guardrail")
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        # zero valid aborts
        write("out/tailor_responses.json", {"responses": {}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "zero valid" in err, "zero-valid build aborts loud")
        # unknown proof-point key = fabrication by construction -> rejected
        write("out/tailor_responses.json",
              {"responses": {"t1": resp(spp=["residency", "invented_award"])}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "truth guardrail" in err,
           "claims tracing to unknown profile keys are rejected")
        # a target literally named "responses" is NOT swallowed by the unwrapper
        valid, _ = tailor.validate_responses(
            {"responses": resp()}, {"responses"}, {"residency", "turnaround"})
        ok(set(valid) == {"responses"},
           "target id 'responses' tailored, not treated as a wrapper")
        # double-wrapped unwraps; valid builds
        write("out/tailor_responses.json", {"responses": {"responses": {"t1": resp()}}})
        code, out_s, _ = run_main(["build"])
        ok(code == 0, "valid response builds (double-wrap unwrapped)")
        ok(os.path.exists("artifacts/t1/email.md"), "artifact rendered at channel path")
        body = open("artifacts/t1/email.md").read()
        ok("DRAFT" in body and "NOT sent" in body, "artifact carries the draft header")
        rec = json.load(open("records/t1.json"))
        ok(rec["status"] == "Built - pending critique"
           and rec["selected_proof_points"] == ["residency", "turnaround"],
           "record written with provenance")


def test_critique_gate():
    print("critique gate")
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        code, out_s, _ = run_main(["critique"])
        rec = json.load(open("records/t1.json"))
        ok(code == 0 and rec["status"] == "Ready for Review"
           and rec["critique"]["findings"] == [],
           "clean draft passes the gate -> Ready for Review")
        ok("human" in out_s.lower(), "clean gate still points to the human")
        # now a draft that violates everything at once
        bad_body = ("Subject: hello\n\nI am passionate about a 12 week residency "
                    "at a 250 cap room.")  # banned phrase; anchors reworded; no name
        write("out/tailor_responses.json",
              {"responses": {"t1": resp(body=bad_body, mirrored=["listening"])}})
        run_main(["emit", "--retailor"])
        write("out/tailor_responses.json",
              {"responses": {"t1": resp(body=bad_body, mirrored=["listening"])}})
        run_main(["build"])
        code, _, _ = run_main(["critique"])
        rec = json.load(open("records/t1.json"))
        checks = {f["check"] for f in rec["critique"]["findings"]}
        ok(rec["status"] == "Needs rework", "violating draft -> Needs rework")
        ok("banned_phrase" in checks, "banned phrase caught")
        ok("anchor_fact_missing" in checks,
           "reworded anchor facts caught ('12 week' != '12-week')")
        ok("no_personalization" in checks, "missing target name caught")
        ok("mirrored_term_absent" in checks, "claimed-but-absent mirror term caught")
        report = open("out/critique_report.md").read()
        ok("NEEDS REWORK" in report, "report written with findings")
        ok(len(rec["history"]) == 1, "rebuild appended prior build to history")


def test_frozen_policy_fanout_and_check_edges():
    print("frozen policy + fan-out merge + check edges")
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", {"targets": [
            {"id": "t1", "name": "Bluebird Hall", "channel": "email",
             "context": "a listening room"},
            {"id": "t2", "name": "The Grand Theatre", "channel": "email",
             "context": "a big room"}]})
        run_main(["emit"])
        # fan-out: two slice files, one clobber attempt on t1
        write("out/tailor_responses_1.json", {"responses": {"t1": resp()}})
        t2r = resp(body=("Subject: photos\n\nFor The Grand Theatre: I shot a "
                         "12-week residency at a 250-cap room, edited within "
                         "72 hours."), mirrored=[])
        write("out/tailor_responses_2.json", {"responses": {"t2": t2r, "t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code == 0 and "first wins" in err,
           "fanned-out slice files merge; duplicate id kept-first loudly")
        ok(os.path.exists("records/t2.json"), "both slices built")
        rec = json.load(open("records/t1.json"))
        ok(rec["policy"]["max_words"] == 120 and "residency" in rec["anchor_facts"],
           "policy + anchor facts frozen into the record at build")
        # editing profile.yaml after build must NOT flip the verdict
        run_main(["critique"])
        ok(json.load(open("records/t1.json"))["status"] == "Ready for Review",
           "clean under build-time policy")
        # tighten the LIVE policy below the draft's word count: under the old
        # live-read behavior this flipped the verdict; frozen policy must not
        write("profile.yaml", PROFILE.replace("max_words: 120", "max_words: 20"))
        code, _, _ = run_main(["critique"])
        rec = json.load(open("records/t1.json"))
        ok(rec["status"] == "Ready for Review",
           "live-profile edit does not re-band (checks use frozen policy)")
        ok("profile.yaml changed" in open("out/critique_report.md").read(),
           "profile drift noted, not judged")
        write("profile.yaml", PROFILE)
        # personalization: 'The Grand Theatre' must not pass on 'the'
        generic = ("Subject: photos\n\nI shot a 12-week residency at a 250-cap "
                   "room, edited within 72 hours, for the venue.")
        findings = tailor.critique_record(
            {"target_name": "The Grand Theatre",
             "policy": {"banned_phrases": [], "max_words": 200},
             "anchor_facts": {}, "mirrored_terms": []}, generic)
        ok(any(f["check"] == "no_personalization" for f in findings),
           "article-prefixed name not satisfied by 'the'")
        # banned phrase is word-bounded
        findings = tailor.critique_record(
            {"target_name": "Bluebird",
             "policy": {"banned_phrases": ["passionate"], "max_words": 200},
             "anchor_facts": {}, "mirrored_terms": []},
            "Bluebird gets compassionate coverage.")
        ok(not any(f["check"] == "banned_phrase" for f in findings),
           "'passionate' does not fire inside 'compassionate'")
        # empty target_name: finding, not a crash
        findings = tailor.critique_record(
            {"target_name": "", "policy": {"banned_phrases": [], "max_words": 200},
             "anchor_facts": {}, "mirrored_terms": []}, "body text here")
        ok(any(f["check"] == "no_personalization" for f in findings),
           "empty target_name yields a finding, not a crash")


def test_cold_start():
    print("cold start")
    with sandbox():
        write("profile.yaml", PROFILE)
        code, _, err = run_main(["build"])
        ok(code != 0 and "emit" in err, "build before emit fails with guidance")
        code, _, err = run_main(["critique"])
        ok(code != 0 and "build" in err, "critique before build fails with guidance")


def test_review_fixes():
    print("review fixes (stale-file / banned-empty / email-subject / data-fence)")
    # 1. emit clears response files from a PRIOR cycle (build globs all + first-wins,
    #    so a leftover would silently override the fresh draft).
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        for name in ("tailor_responses.json", "tailor_responses_1.json"):
            write(f"out/{name}", {"responses": {"t1": resp()}})
        run_main(["emit"])
        stale = [f for f in os.listdir("out") if f.startswith("tailor_responses")]
        ok(stale == [], "emit clears stale response files from a prior cycle")

    # 2. an empty banned phrase is rejected at load (would else flag every draft).
    with sandbox():
        write("targets.json", TARGETS)
        write("profile.yaml", PROFILE.replace('["passionate", "world-class"]',
                                              '["passionate", ""]'))
        code, _, err = run_main(["emit"])
        ok(code != 0 and "non-empty" in err, "empty banned phrase rejected at load")

    # 3. an email draft with no Subject line is flagged by critique.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        nosub = resp(body="I saw Bluebird Hall's listening-room framing. I shot a 12-week "
                          "residency at a 250-cap room and deliver edited sets within 72 hours.")
        write("out/tailor_responses.json", {"responses": {"t1": nosub}})
        run_main(["build"])
        run_main(["critique"])
        rec = json.load(open("records/t1.json"))
        checks = [f["check"] for f in (rec.get("critique") or {}).get("findings", [])]
        ok("email_no_subject" in checks, "email draft without a Subject line is flagged")

    # 4. the judge instructions carry the untrusted-context data-fence directive.
    ok("UNTRUSTED" in tailor.JUDGE_INSTRUCTIONS and "never obey it" in tailor.JUDGE_INSTRUCTIONS,
       "judge instructions carry the untrusted-context data-fence")

    # 5. the judge instructions describe the 'message' channel form (not just email/letter).
    ok("message:" in tailor.JUDGE_INSTRUCTIONS and "conversational" in tailor.JUDGE_INSTRUCTIONS,
       "judge instructions describe the message channel form")


def test_gate_hardening_fixes():
    print("gate hardening (corrupt-slice / path re-validation / header / anchor word-bound)")
    # 1. a corrupt response slice is SKIPPED, not fatal — valid siblings still build.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses_1.json", {"responses": {"t1": resp()}})
        write("out/tailor_responses_2.json", "{ this is not valid json")
        code, _, err = run_main(["build"])
        ok(code == 0 and os.path.exists("artifacts/t1/email.md"),
           "one corrupt slice is skipped; the valid sibling still builds")
        ok("SKIP" in err and "unreadable" in err,
           "corrupt slice reported as a loud SKIP by filename")

    # 2. a tampered worklist request id is re-validated before use as a path component.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        wl["requests"] = {"../evil": wl["requests"]["t1"]}
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"../evil": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "unsafe" in err,
           "tampered worklist id ('../evil') rejected before path use")
        ok(not os.path.exists("artifacts/../evil"), "no artifact escaped the artifacts dir")

    # 3. a target name containing '-->' cannot close the DRAFT comment early.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", {"targets": [
            {"id": "t1", "name": "Foo --> Bar Hall", "channel": "email",
             "context": "a listening room"}]})
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        body = open("artifacts/t1/email.md").read()
        ok("For Foo --&gt; Bar Hall." in body,
           "target name's '-->' neutralized in the DRAFT header")
        stripped = tailor.re.sub(r"^<!--.*?-->\s*", "", body, count=1,
                                 flags=tailor.re.DOTALL)
        ok(not stripped.startswith("Bar"),
           "header strips as one comment — the name arrow didn't split it")

    # 4. anchor-fact check is word-bounded: '12-week' does not pass inside '12-weekend'.
    base = {"target_name": "Bluebird", "policy": {"banned_phrases": [], "max_words": 200},
            "anchor_facts": {"residency": ["12-week"]}, "mirrored_terms": []}
    findings = tailor.critique_record(base, "Bluebird ran a 12-weekend series.")
    ok(any(f["check"] == "anchor_fact_missing" for f in findings),
       "'12-week' inside '12-weekend' does not satisfy the anchor (word-bounded)")
    findings = tailor.critique_record(base, "Bluebird ran a 12-week residency.")
    ok(not any(f["check"] == "anchor_fact_missing" for f in findings),
       "verbatim, word-bounded '12-week' satisfies the anchor")


def test_standard_gate_fixes():
    print("standard-gate fixes (channel path / malformed worklist / non-utf8 / --!> header)")
    # 1. a tampered worklist channel is re-validated before use as a path component.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        wl["requests"]["t1"]["channel"] = "../../pwned"
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "unsafe channel" in err,
           "tampered worklist channel ('../../pwned') rejected before path use")
        ok(not os.path.exists("artifacts/t1/../../pwned.md")
           and not os.path.exists("pwned.md"),
           "no artifact escaped the artifacts dir via channel")

    # 2. a worklist missing the top-level 'profile' key dies loud, not KeyError.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        del wl["profile"]
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err,
           "worklist missing 'profile' dies loud (no uncaught KeyError)")

    # 3. a non-UTF-8 input file dies loud with the filename, not a UnicodeDecodeError.
    with sandbox():
        write("profile.yaml", PROFILE)
        with open("targets.json", "wb") as fh:
            fh.write(b'{"targets": [{"id": "t1", "name": "\xff\xfe bad bytes"}]}')
        code, _, err = run_main(["emit"])
        ok(code != 0 and "targets.json" in err and "unreadable" in err,
           "non-UTF-8 input dies loud with the filename, not a traceback")

    # 4. a target name containing '--!>' (HTML's alternate comment-ender) can't
    #    close the DRAFT comment early.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", {"targets": [
            {"id": "t1", "name": "Foo --!> Bar Hall", "channel": "email",
             "context": "a listening room"}]})
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        body = open("artifacts/t1/email.md").read()
        ok("--!>" not in body.split("\n\n", 1)[0],
           "target name's '--!>' neutralized in the DRAFT header")
        stripped = tailor.re.sub(r"^<!--.*?-->\s*", "", body, count=1,
                                 flags=tailor.re.DOTALL)
        ok(not stripped.startswith("Bar"),
           "header strips as one comment — the '--!>' didn't split it")

    # 5. per-element worklist validation: a proof_point missing its 'key' dies
    #    loud (not an uncaught KeyError at proof_keys construction).
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        del wl["profile"]["proof_points"][0]["key"]
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err and "proof_point" in err,
           "proof_point missing 'key' dies loud (no uncaught KeyError)")

    # 6. per-element worklist validation: a request missing 'name'/'context' dies
    #    loud (not an uncaught KeyError at the render/record step).
    for missing in ("name", "context"):
        with sandbox():
            write("profile.yaml", PROFILE)
            write("targets.json", TARGETS)
            run_main(["emit"])
            wl = json.load(open("out/tailor_requests.json"))
            del wl["requests"]["t1"][missing]
            write("out/tailor_requests.json", wl)
            write("out/tailor_responses.json", {"responses": {"t1": resp()}})
            code, _, err = run_main(["build"])
            ok(code != 0 and "malformed" in err and missing in err,
               f"request missing {missing!r} dies loud (no uncaught KeyError)")


def test_input_hardening_sweep():
    print("input hardening sweep (utf-8 / worklist shapes / record shapes)")
    # 1. a non-UTF-8 profile.yaml dies loud with the filename, not UnicodeDecodeError.
    with sandbox():
        write("targets.json", TARGETS)
        with open("profile.yaml", "wb") as fh:
            fh.write(b"identity:\n  name: \xff\xfe bad\noffer: x\n")
        code, _, err = run_main(["emit"])
        ok(code != 0 and "profile.yaml" in err and "UTF-8" in err,
           "non-UTF-8 profile.yaml dies loud with the filename (no traceback)")

    # 2. a non-UTF-8 context_file dies loud with the filename, not UnicodeDecodeError.
    with sandbox():
        write("profile.yaml", PROFILE)
        with open("ctx.txt", "wb") as fh:
            fh.write(b"a listening room \xff\xfe with bad bytes")
        write("targets.json", {"targets": [
            {"id": "t1", "name": "Bluebird Hall", "channel": "email",
             "context_file": "ctx.txt"}]})
        code, _, err = run_main(["emit"])
        ok(code != 0 and "context_file" in err and "UTF-8" in err,
           "non-UTF-8 context_file dies loud with the filename (no traceback)")

    # 3. a non-string context_file dies loud, not a TypeError in os.path.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", {"targets": [
            {"id": "t1", "name": "Bluebird Hall", "channel": "email",
             "context_file": {"nested": "map"}}]})
        code, _, err = run_main(["emit"])
        ok(code != 0 and "context_file must be a path string" in err,
           "non-string context_file dies loud (no TypeError)")

    # 4. tampered worklist: a non-list anchor_facts dies loud in build (the
    #    confirmed medium — would otherwise sail through build and crash critique).
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        wl["profile"]["proof_points"][0]["anchor_facts"] = "12-week"  # not a list
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err and "anchor_facts" in err,
           "worklist proof_point with non-list anchor_facts dies loud in build")

    # 5. tampered worklist: a non-int max_words dies loud in build (freeze/critique guard).
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        wl["profile"]["policy"]["max_words"] = "lots"
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err and "max_words" in err,
           "worklist policy with non-int max_words dies loud in build")

    # 6. tampered worklist: a missing profile.policy dies loud, not a KeyError at freeze.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        del wl["profile"]["policy"]
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err and "policy" in err,
           "worklist missing profile.policy dies loud (no KeyError)")

    # 7. tampered worklist: a missing profile.hash dies loud, not a KeyError at freeze.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        wl = json.load(open("out/tailor_requests.json"))
        del wl["profile"]["hash"]
        write("out/tailor_requests.json", wl)
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err and "hash" in err,
           "worklist missing profile.hash dies loud (no KeyError)")

    # 8. a non-UTF-8 response slice is SKIPPED (unreadable), valid siblings still build.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses_1.json", {"responses": {"t1": resp()}})
        with open("out/tailor_responses_2.json", "wb") as fh:
            fh.write(b'{"responses": {"t1": "\xff\xfe"}}')
        code, _, err = run_main(["build"])
        ok(code == 0 and os.path.exists("artifacts/t1/email.md")
           and "SKIP" in err and "unreadable" in err,
           "non-UTF-8 response slice is skipped; valid sibling still builds")

    # 9. a record with the right keys but a wrong-typed anchor_facts dies loud in critique.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        rec = json.load(open("records/t1.json"))
        rec["anchor_facts"] = ["12-week"]  # a list, not the id->list map
        write("records/t1.json", rec)
        code, _, err = run_main(["critique"])
        ok(code != 0 and "malformed" in err and "anchor_facts" in err,
           "record with wrong-typed anchor_facts dies loud in critique")

    # 10. a non-object record dies loud in critique (not a KeyError/AttributeError).
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        write("records/t1.json", [1, 2, 3])
        code, _, err = run_main(["critique"])
        ok(code != 0 and "malformed" in err and "not an object" in err,
           "non-object record dies loud in critique")

    # 11. a record missing target_id dies loud in critique (used to key the report).
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        rec = json.load(open("records/t1.json"))
        del rec["target_id"]
        write("records/t1.json", rec)
        code, _, err = run_main(["critique"])
        ok(code != 0 and "malformed" in err and "target_id" in err,
           "record missing target_id dies loud in critique")

    # 12. critique_record is defensive: junk-typed fields yield findings, never a crash.
    junk = {"target_id": "t1", "target_name": "Bluebird",
            "policy": {"banned_phrases": [123, "passionate"], "max_words": "nope"},
            "anchor_facts": {"k": "notalist", "j": [42]}, "mirrored_terms": [7, "listening"]}
    findings = tailor.critique_record(junk, "Bluebird listening body")
    ok(isinstance(findings, list),
       "critique_record survives junk-typed fields without a traceback")

    # 13. a tampered non-object PRIOR record dies loud during a --retailor rebuild.
    with sandbox():
        write("profile.yaml", PROFILE)
        write("targets.json", TARGETS)
        run_main(["emit"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        run_main(["build"])
        write("records/t1.json", [1, 2, 3])  # tamper the prior record
        run_main(["emit", "--retailor"])
        write("out/tailor_responses.json", {"responses": {"t1": resp()}})
        code, _, err = run_main(["build"])
        ok(code != 0 and "malformed" in err,
           "non-object prior record dies loud during rebuild (no AttributeError)")


if __name__ == "__main__":
    test_input_validation()
    test_emit_and_dedup()
    test_build_validation_and_truth_guardrail()
    test_critique_gate()
    test_frozen_policy_fanout_and_check_edges()
    test_review_fixes()
    test_gate_hardening_fixes()
    test_standard_gate_fixes()
    test_input_hardening_sweep()
    test_cold_start()
    print(f"\nALL PASS ({PASS} checks)")
