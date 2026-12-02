# Capture the notes payloads of summary_trial.py (mode capture: input.json) or replay saved answers through its span
# check and guard (mode replay: ANSWERS=file). Usage: python scripts/replay_trial.py capture|replay DIR rec-... [summary_trial options]
# Run from the repo root with PYTHONPATH=src. DIR is a mode-700 folder in the State root.
import importlib.util, json, os, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("st", "scripts/summary_trial.py"); st = importlib.util.module_from_spec(spec); spec.loader.exec_module(st)
mode, D = sys.argv[1], Path(sys.argv[2]); argv = sys.argv[3:]
captured = {}
answers = json.loads((D / os.environ.get("ANSWERS", "answers.json")).read_text()) if mode == "replay" else {}
order = [a for a in argv if a.startswith("rec-")]
def client(payload):
    rec_id = order[len(captured)]
    captured[rec_id] = {"messages": payload["messages"], "format": payload["format"]}
    content = json.dumps(answers[rec_id], ensure_ascii=False) if mode == "replay" else json.dumps({"text_quality": "good", "gist": "", "items": []})
    return {"message": {"content": content}}
code = st.run(argv, client=client)
if mode == "capture":
    fd = os.open(D / "input.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as h: json.dump(captured, h, ensure_ascii=False, indent=1)
sys.exit(code)
