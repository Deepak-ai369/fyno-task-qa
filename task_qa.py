#!/usr/bin/env python3
"""task_qa - check a batch of expert-written tasks before it reaches a training set.

Every task in a dataset has to carry the same promises: a prompt, a rubric whose
weights add up, an answer, and two independent expert checks that agree. One broken
task does not fail loudly, it just quietly teaches the wrong thing, so the checks
belong at intake.

This reads a batch and reports, per task, what is wrong and what a reviewer has to
look at, then a summary of coverage by language and domain.

Usage:
    python3 task_qa.py tasks.json
    python3 task_qa.py --selftest
"""
import argparse
import json
import re
import sys

REQUIRED = ("id", "prompt", "language", "domain", "rubric", "answer", "checks")
MIN_CHECKS = 2
WEIGHT_TOLERANCE = 0.001
MIN_ANSWER_CHARS = 20


def normalise(text):
    """Compare prompts without being fooled by spacing or case."""
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def check_task(task, seen_prompts):
    """Every problem with one task, as a list of short reasons."""
    problems = []

    for field in REQUIRED:
        if field not in task or task[field] in (None, "", [], {}):
            problems.append("missing %s" % field)
    if problems:
        return problems

    prompt_key = normalise(task["prompt"])
    if prompt_key in seen_prompts:
        problems.append("duplicate of %s" % seen_prompts[prompt_key])
    else:
        seen_prompts[prompt_key] = task["id"]

    if len(task["answer"].strip()) < MIN_ANSWER_CHARS:
        problems.append("answer too short to grade against")

    rubric = task["rubric"]
    if not isinstance(rubric, list) or not rubric:
        problems.append("rubric is empty")
    else:
        weights = []
        for item in rubric:
            if "criterion" not in item or not str(item["criterion"]).strip():
                problems.append("rubric item with no criterion")
            if "weight" not in item:
                problems.append("rubric item with no weight")
            else:
                weights.append(float(item["weight"]))
        if weights and abs(sum(weights) - 1.0) > WEIGHT_TOLERANCE:
            problems.append("rubric weights add to %.3f, not 1.0" % sum(weights))

    checks = task["checks"]
    if not isinstance(checks, list) or len(checks) < MIN_CHECKS:
        problems.append("fewer than %d expert checks" % MIN_CHECKS)
    else:
        experts = [check.get("expert") for check in checks]
        if len(set(experts)) != len(experts):
            problems.append("the same expert checked it twice")
        verdicts = {check.get("verdict") for check in checks}
        if len(verdicts) > 1:
            problems.append("expert checks disagree, needs adjudication")

    return problems


def review(tasks):
    """Per-task findings plus coverage counts."""
    seen_prompts = {}
    rows = []
    for task in tasks:
        problems = check_task(task, seen_prompts)
        rows.append({"id": task.get("id") or "?", "problems": problems})

    languages = {}
    domains = {}
    for task in tasks:
        languages[task.get("language") or "?"] = languages.get(task.get("language") or "?", 0) + 1
        domains[task.get("domain") or "?"] = domains.get(task.get("domain") or "?", 0) + 1

    clean = sum(1 for row in rows if not row["problems"])
    return {
        "rows": rows,
        "total": len(tasks),
        "clean": clean,
        "languages": dict(sorted(languages.items(), key=lambda kv: -kv[1])),
        "domains": dict(sorted(domains.items(), key=lambda kv: -kv[1])),
    }


def report(tasks):
    result = review(tasks)
    lines = ["%d task(s), %d clean, %d need a look."
             % (result["total"], result["clean"], result["total"] - result["clean"])]
    for row in result["rows"]:
        if row["problems"]:
            lines.append("  %-10s %s" % (row["id"], "; ".join(row["problems"])))
    lines.append("")
    lines.append("languages: %s" % ", ".join("%s %d" % kv for kv in result["languages"].items()))
    lines.append("domains:   %s" % ", ".join("%s %d" % kv for kv in result["domains"].items()))
    thin = [language for language, count in result["languages"].items() if count < 2]
    if thin:
        lines.append("thin coverage (one task only): %s" % ", ".join(sorted(thin)))
    return "\n".join(lines)


GOOD = {
    "id": "t-001", "language": "hi", "domain": "math",
    "prompt": "A shop sells 3 pens for 12 rupees. What do 7 pens cost?",
    "answer": "Each pen costs 4 rupees, so 7 pens cost 28 rupees.",
    "rubric": [{"criterion": "per-pen price stated", "weight": 0.4},
               {"criterion": "final answer 28", "weight": 0.6}],
    "checks": [{"expert": "e-1", "verdict": "pass"}, {"expert": "e-2", "verdict": "pass"}],
}
WEIGHT_BROKEN = dict(GOOD, id="t-002", prompt="What is 15 percent of 240?",
                     rubric=[{"criterion": "method", "weight": 0.5},
                             {"criterion": "answer 36", "weight": 0.2}])
ONE_CHECK = dict(GOOD, id="t-003", prompt="Name three prime numbers above 20.",
                 checks=[{"expert": "e-1", "verdict": "pass"}])
DISAGREE = dict(GOOD, id="t-004", prompt="Explain why the sky looks blue.",
                checks=[{"expert": "e-1", "verdict": "pass"},
                        {"expert": "e-2", "verdict": "fail"}])
SAME_EXPERT = dict(GOOD, id="t-005", prompt="Convert 2 kilometres to metres.",
                   checks=[{"expert": "e-1", "verdict": "pass"},
                           {"expert": "e-1", "verdict": "pass"}])
DUPLICATE = dict(GOOD, id="t-006", prompt="  a shop sells 3 pens for 12 rupees.   what do 7 pens cost? ")
SHORT = dict(GOOD, id="t-007", prompt="What is 9 times 9?", answer="81")
MISSING = {"id": "t-008", "prompt": "Which gas do plants take in?", "language": "en"}


def selftest():
    tasks = [GOOD, WEIGHT_BROKEN, ONE_CHECK, DISAGREE, SAME_EXPERT, DUPLICATE, SHORT, MISSING]
    result = review(tasks)

    assert result["total"] == 8, result["total"]
    assert result["clean"] == 1, [row for row in result["rows"] if not row["problems"]]

    by_id = {row["id"]: row["problems"] for row in result["rows"]}
    assert by_id["t-001"] == [], by_id["t-001"]
    assert "rubric weights add to 0.700, not 1.0" in by_id["t-002"], by_id["t-002"]
    assert "fewer than 2 expert checks" in by_id["t-003"], by_id["t-003"]
    assert "expert checks disagree, needs adjudication" in by_id["t-004"], by_id["t-004"]
    assert "the same expert checked it twice" in by_id["t-005"], by_id["t-005"]
    assert "duplicate of t-001" in by_id["t-006"], by_id["t-006"]
    assert "answer too short to grade against" in by_id["t-007"], by_id["t-007"]
    assert "missing domain" in by_id["t-008"], by_id["t-008"]

    # A missing field stops the rest of the checks rather than cascading.
    assert len(by_id["t-008"]) == 4, by_id["t-008"]

    text = report(tasks)
    assert text.startswith("8 task(s), 1 clean, 7 need a look."), text
    assert "thin coverage (one task only): en" in text, text
    print("all checks passed")


def main(argv):
    if "--selftest" in argv:
        selftest()
        return 0
    parser = argparse.ArgumentParser(description="Check expert-written tasks before they enter a dataset.")
    parser.add_argument("path")
    args = parser.parse_args(argv[1:])
    with open(args.path, encoding="utf-8") as handle:
        print(report(json.load(handle)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
