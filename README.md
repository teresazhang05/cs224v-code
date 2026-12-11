# Tracing errors and testing corrections
An example implementation of the two-part workflow in our CS224V project (our raw data and results are too large for github)

Part 1 reviews recorded agent work forward and backward, examines patterns
across the task, and consolidates the findings. Part 2 proposes a correction
for one finding, checks it independently, and compares continued work with
and without the correction.

## Setup
Use Python 3.10 or later:
```sh
python -m pip install -r requirements.txt
python -m unittest
```

Run the tests locally with deterministic fixtures. `example.json` shows the
input format using a synthetic trace.
Store initial instructions in `task` and later instructions in ordered `steps`.

## Use

```python
import json
from pipeline import audit, test_correction

trace = json.load(open("example.json"))
result = audit(trace, call_agent)
finding = next((f for f in result["report"]["findings"]
                if f["status"] == "supported"), None)
if finding is not None:
    experiment = test_correction(
        trace, finding, "step-2", call_agent, replay, repeats=3
    )
```

Supply two functions for the model and task environment:
```python
def call_agent(role, prompt, payload, schema):
    # Start a fresh agent context; return one JSON object matching schema.
    ...

def replay(prefix, correction, run, checks):
    # Restore a fresh task environment, continue the agent, and evaluate it.
    # correction is None in the unchanged condition.
    ...
```

`call_agent` receives the stage prompt, its input, and its output schema.
Use separate contexts for independent reviews and correction checking.

`replay` receives the same checkpoint prefix, run index, and target/preservation
checks in both conditions. Restore separate environments with the same model,
tools, budget, and evaluation settings; introduce only the approved correction
in the corrected condition. Use the checkpoint ID to restore its saved state.

Return the replay fields in `schemas.py`, including completion status,
target and preservation results, score, and evidence. Use `null` for an
unmeasured outcome. Record information availability and use separately.
Use `failed` for execution failures and `completed` for finished runs, including
those with low scores. Summaries use completed runs with measured outcomes;
`trials` retains every attempt.
