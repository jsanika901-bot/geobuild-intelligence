#!/bin/bash
# Runs in Harbor's separate verifier container, after the agent finishes; the deliverables arrive as artifacts at their
# paths in the task container. This takes the submission.zip the grader reads, then verify.py runs the task's grader
# here as the user `grader`, any judge calls it makes (JUDGE_BASE_URL, JUDGE_API_KEY and JUDGE_MODEL) relayed. paper_score.py then
# scores the grade by the final scoring rule (0.4 p + 0.6 [h=1] O', tests/paper_score.py), the reward (the grader's own score stays in grade.json).
# A grading that fails twice writes GRADER_FAILED.txt and no reward, so the task is
# not measured.
set -u
# remove everything the agent phase left in /logs/verifier, of any type (Harbor's open test-stdout.txt stays)
find /logs/verifier -mindepth 1 -maxdepth 1 ! -name test-stdout.txt -exec rm -rf -- {} + 2>/dev/null
mkdir -p /logs/verifier/submission
# the two paths the submission may be at, tried in this order; a regular file reached through no symlink
for cand in "/filesystem/field_eng__constructability_4d__blind/output/submission.zip" "/filesystem/filesystem/field_eng__constructability_4d__blind/output/submission.zip"; do
  if [ -f "$cand" ] && [ ! -L "$cand" ] && [ "$(realpath -e "$cand")" = "$(realpath -e /filesystem)/${cand#/filesystem/}" ]; then
    cp -P "$cand" "/logs/verifier/submission/submission.zip"
    break
  fi
done
[ -f "/logs/verifier/submission/submission.zip" ] || echo "no output/submission.zip under /filesystem/field_eng__constructability_4d__blind" > /logs/verifier/no_output.txt

for attempt in 1 2; do
  if python3 /tests/verify.py --submission /logs/verifier/submission --out /logs/verifier/grade.json \
       >> /logs/verifier/grade.log 2>&1; then
    # the paper's score of this grade (paper_score.py): its re-score reads the grade and, where it needs to, the
    # submission as the grader does, as the user `grader`, within a time limit; root then makes it grade.json's reward,
    # keeping the grader's own as grader_reward. A grade it cannot re-score is a grading that failed.
    paper=$(mktemp /tmp/paper_score.XXXXXX)
    if timeout -k 10 1200 runuser -u grader -- env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp TMPDIR=/tmp \
         python3 -I -B /tests/paper_score.py score --verifier /logs/verifier \
         --submission /logs/verifier/submission/submission.zip --grader-dir /grader \
         > "$paper" 2>> /logs/verifier/grade.log \
       && python3 -I -B -S /tests/paper_score.py apply --result "$paper" --grade /logs/verifier/grade.json \
         >> /logs/verifier/grade.log 2>&1; then
      python3 -I -S - <<'PY' && exit 0
import json, math
r = json.load(open("/logs/verifier/grade.json"))["reward"]
if not (isinstance(r, (int, float)) and math.isfinite(r) and 0 <= r <= 1):
    raise SystemExit(f"grade.json's reward {r!r} is not a number from 0 to 1")
json.dump({"reward": r}, open("/logs/verifier/reward.json", "w"))
PY
    fi
  fi
  sleep 5
done
tail -n 20 /logs/verifier/grade.log > /logs/verifier/GRADER_FAILED.txt
