# Verifier

Harbor grades this task in a verifier container of its own, built from `Dockerfile` (the grader's own image), after
the agent finishes. The agent's `submission.zip` arrives there as an artifact, and `test.sh` passes it to
`verify.py`, which runs the task's grader in `grading/` as the unprivileged user `grader`. Its judge calls, if it makes
any, go to a relay on the container's loopback, which alone holds the judge's key (`JUDGE_BASE_URL`, `JUDGE_API_KEY`,
`JUDGE_MODEL`; no value of them is in this folder). `grade.json` records the reward; a grading that fails leaves
`GRADER_FAILED.txt` and no reward, so the trial is not measured.

The reward is not the grader's own score but the final scoring rule (0.4 p + 0.6 [h=1] O', tests/paper_score.py), which `paper_score.py` computes from
`grade.json` after the grader (as `grader`, with the submission where it needs it) and writes there; the
grader's score stays in `grade.json` as `grader_reward`, and a grade it cannot re-score counts as a failed
grading.
