# task_qa

Check a batch of expert-written tasks before it goes into a dataset: every task carries
the same promises or it does not ship.

A task needs a prompt, a rubric whose weights add up, an answer worth grading, and two
independent expert checks that agree. One broken task does not fail loudly, it quietly
teaches the wrong thing, so the check belongs at intake rather than in a review queue.

## Run it

```bash
python3 task_qa.py tasks.json
python3 task_qa.py --selftest
```

Input shape:

```json
[{"id": "t-001", "language": "hi", "domain": "math",
  "prompt": "A shop sells 3 pens for 12 rupees. What do 7 pens cost?",
  "answer": "Each pen costs 4 rupees, so 7 pens cost 28 rupees.",
  "rubric": [{"criterion": "per-pen price stated", "weight": 0.4},
             {"criterion": "final answer 28", "weight": 0.6}],
  "checks": [{"expert": "e-1", "verdict": "pass"}, {"expert": "e-2", "verdict": "pass"}]}]
```

## What it flags

- a missing field, reported once rather than cascading into five follow-on errors
- rubric weights that do not sum to 1.0, printed with the actual total
- fewer than two expert checks, or the same expert checking the same task twice
- expert checks that disagree, which means the task needs adjudication, not a pass
- a duplicate prompt, found after collapsing case and whitespace
- an answer too short to grade against
- thin coverage: a language that appears only once in the batch

The summary prints counts by language and domain, so a batch that is 90 percent English
shows up before it is delivered rather than after.

## Limits

It checks the shape of a task, not whether the answer is right. Judgement about content
is what the two experts are for, and this only makes sure their work is complete and
independent before anyone counts it.

Python 3 standard library only.

Deepak Adhikari - https://deepak-ai369.github.io
