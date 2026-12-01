# Deterministic agent-loop lab

This offline Python lab shows how Pydantic AI validates tool arguments, feeds
validation errors back to a scripted model, and stops when the retry budget is
exhausted. The CLI uses a fixed synthetic fixture and prints JSON.

In the recovery scenario, the script first supplies an integer where the tool
expects one of two category strings. The framework returns validation feedback.
The script resubmits the fixture with the category `alert`, and the classifier
runs once. The typed output records the outcome and the number of classification
attempts.

```json
{"category":"alert","action":"inspect","attempts":2}
```

The two allowed categories are `alert` (action `inspect`) and `noise` (action
`skip`). The default retry budget is 2. A budget of N allows N+1 classification
attempts, including rejected calls. A separate limit bounds total model requests.

## Run on Linux or WSL

Use Python 3.11 or newer and uv. Provision the pinned dependencies from PyPI
before running the offline checks. In a Linux shell, run:

```sh
uv sync --locked --python 3.11
export UV_OFFLINE=1 OTEL_SDK_DISABLED=true LOGFIRE_SEND_TO_LOGFIRE=false
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -q
.venv/bin/python agent.py --scenario recover
.venv/bin/python agent.py --scenario exhaust
```

The `exhaust` scenario reports `{"attempts": 3, "error": "retry_exhausted"}`
and exits with status 1. The `unknown` scenario rejects an unlisted category
and also exits with status 1. The `valid` scenario succeeds in one attempt.

The tests check validation feedback, exact attempt and execution counts, typed
results, and CLI exit codes. The test guard denies DNS, outgoing connections,
datagram sends, binds, and listeners. The strict guard requires Linux or WSL
because native Windows asyncio creates a temporary TCP listener for its internal
socket pair. The scripted scenarios measure framework behavior with fixed
fixtures. The lab has no live model provider or external actions.

## Source and dependency pins

The [Pydantic AI reference snapshot](https://github.com/pydantic/pydantic-ai/commit/3809c1b861036197de4a06ae3ee38e27e5455100)
documents the upstream APIs. The lab installs
[`pydantic-ai-slim==2.63.0`](https://pypi.org/project/pydantic-ai-slim/2.63.0/),
released from [tag `v2.63.0`](https://github.com/pydantic/pydantic-ai/releases/tag/v2.63.0)
at `e2fbcf609852600e2f2e2eabb18c0b233c49a937`, 71 commits before the reference
snapshot. The lockfile pins pytest 9.0.2 and all transitive dependencies.
[Dependency licenses](DEPENDENCY-LICENSES.md)
