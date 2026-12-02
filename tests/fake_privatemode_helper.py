"""A fake `send_one.mjs` for tests: no network, no SDK. Fictional answers only.

Usage (as cloud.helper_sender runs it): python fake_privatemode_helper.py SCENARIOS CAPTURE KEY_PATH TIMEOUT
SCENARIOS is a JSON list; call n uses entry n (the last entry repeats): {"exit": int, "stdout": str or object,
"stderr": str, "sleep": seconds}. Each call appends {"argv": [...], "stdin": <payload>} to CAPTURE (JSON lines).
"""

import json
import sys
import time

scenarios_path, capture_path, *rest = sys.argv[1:]
stdin = sys.stdin.read()
with open(capture_path, "a", encoding="utf-8") as capture:
    capture.write(json.dumps({"argv": rest, "stdin": json.loads(stdin)}) + "\n")
with open(capture_path, encoding="utf-8") as capture:
    call = sum(1 for _ in capture) - 1
with open(scenarios_path, encoding="utf-8") as f:
    scenarios = json.load(f)
scenario = scenarios[min(call, len(scenarios) - 1)]
time.sleep(scenario.get("sleep", 0))
out = scenario.get("stdout", "")
sys.stdout.write(out if isinstance(out, str) else json.dumps(out) + "\n")
sys.stderr.write(scenario.get("stderr", ""))
sys.exit(scenario.get("exit", 0))
