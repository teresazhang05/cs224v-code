# Tracing errors and testing corrections
An example implementation of the two-part workflow in our CS224V project (our raw data and results are too large for github)

Part 1 reviews recorded agent work forward and backward, examines patterns
across the task, and consolidates the findings. Part 2 proposes a correction
for one finding, checks it independently, and compares continued work with
and without the correction.

This is a cleaned release implementation assembled from the study's prompts
and procedures. It is not the historical benchmark harness and does not
reproduce the paper's result tables on its own.

## Setup
Use Python 3.10 or later:
```sh
python -m pip install -r requirements.txt
python -m unittest
```

The tests use fake agents and replay functions; they make no model calls.
`example.json` is a synthetic trace showing the input format.
Keep initial instructions in `task` and later instructions in chronological
`steps`, so a checkpoint prefix does not contain future requirements.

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
Use isolated contexts for independent reviews and correction checking. JSON
validation does not verify the model's evidence.

`replay` receives the same checkpoint prefix, run index, and target/preservation
checks in both conditions. Restore separate environments with the same model,
tools, budget, and evaluation settings; introduce only the approved correction
in the corrected condition. Checkpoint IDs must resolve to a saved state;
this repository does not restore benchmark states.

Return the replay fields in `schemas.py`, including completion status,
target and preservation results, score, and evidence. Use `null` for an
unmeasured outcome. Information remaining available and information actually
used are separate fields. Do not count incomplete runs as successful repairs.
Use `failed` for execution failures; a finished run with a low score is still
`completed`. Summaries use completed runs with measured outcomes, while all
attempts remain in `trials`.

## Scope

Prompts and schemas are adapted from the project's forward/backward review,
task-wide investigation, and correction/checking procedures. Earlier
experiments used task-specific investigations; this release collects the
shared workflow into one interface. Benchmark data, saved environments,
model clients, and benchmark evaluators are not included.
The runner makes one review pass and one correction/check pass. Evidence
requests are returned for follow-up; requested revisions or declined corrections
stop before replay. Follow-up loops and benchmark-specific reminder or
combined-correction comparisons are outside this minimal runner.
