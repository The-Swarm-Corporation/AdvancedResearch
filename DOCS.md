# Advanced Research System - API Documentation

## Table of Contents

- [Overview](#overview)
- [AdvancedResearch Class](#advancedresearch-class)
  - [Constructor Parameters](#constructor-parameters)
  - [Methods](#methods)
  - [Attributes](#attributes)
- [Functions](#functions)
- [Usage Tracking](#usage-tracking)
- [Types and Enums](#types-and-enums)
- [Configuration Examples](#configuration-examples)
- [Error Handling](#error-handling)
- [Environment Variables](#environment-variables)
- [File Outputs](#file-outputs)

## Overview

AdvancedResearch implements the orchestrator-worker pattern from Anthropic's ["How we built our multi-agent research system"](https://www.anthropic.com/research/multi-agent-research-system) on the Swarms framework and one API:

- **Swarms framework** (`pip install swarms`) runs every agent: the lead researcher, the search subagents and the citation agent are each a stateless swarms `Agent` that runs in your process and calls the model provider directly.
- **Exa** (`https://api.exa.ai/search`) is the web search the subagents use.

A run goes through four stages:

1. **Plan.** The lead researcher judges the query's complexity (simple, comparison, complex) and writes one subtask per subagent: an objective, 2 or 3 search queries, an output format and boundaries.
2. **Search.** The subagents run in parallel. Each round, a subagent searches Exa for its queries in parallel, the results are added to a numbered source list shared by the whole run, and the subagent records findings that cite those numbers. It can ask for narrower follow-up searches, which run in the next round, up to `worker_search_rounds`.
3. **Report.** The lead researcher writes the report from all findings and ends it with a decision: does a gap need another research round? If so, and `max_loops` allows, the next round plans subtasks for the gaps only.
4. **Cite.** The citation agent checks each claim against the source text of the sources cited, and fixes or removes unsupported citations. A references section is built from the sources the final report cites.

## AdvancedResearch Class

```python
from advanced_research import AdvancedResearch
```

### Constructor Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `id` | `str \| None` | new id per instance | Session id, used for the export file name |
| `name` | `str` | `"Advanced Research"` | Name of the research system |
| `description` | `str` | `"Advanced Research"` | Description of the research system |
| `worker_model_name` | `str` | `"gpt-5.4-mini"` | Model for the search subagents: any model name the swarms `Agent` accepts |
| `worker_max_tokens` | `int` | `3000` | Maximum output tokens per subagent call |
| `director_agent_name` | `str` | `"Director-Agent"` | Name of the lead researcher |
| `director_model_name` | `str` | `"gpt-5.5"` | Model for planning, the report and the citation pass |
| `director_max_tokens` | `int` | `4000` | Maximum output tokens for the planning, report and citation calls |
| `output_type` | `str` | `"final"` | What `run()` returns; see [Output types](#output-types) |
| `max_loops` | `int` | `1` | Most research rounds. The lead stops early when the report has no gaps worth another round |
| `export_on` | `bool` | `False` | Save the session to `examples/outputs/<id>.json` after each run |
| `director_max_loops` | `int` | `1` | Agent loops for each lead researcher call |
| `verbose` | `bool` | `False` | Print every agent reply (plan, search subagents, report, citations) to the console as it arrives |
| `config` | `AdvancedResearchAdditionalConfig \| None` | module defaults | Subagent and search settings; see [AdvancedResearchAdditionalConfig](#advancedresearchadditionalconfig) |
| `director_reasoning_effort` | `str \| None` | `None` | Reasoning effort for the lead researcher, such as `"low"`, `"medium"` or `"high"`. `None` keeps the model's default |
| `worker_reasoning_effort` | `str \| None` | `None` | Reasoning effort for the search subagents |
| `variant` | `str` | `"standard"` | `"auto"` lets the lead researcher choose the settings for each query; see below |

`output_type` must be one of the output types, or the constructor raises `ValueError`. The same goes for `variant`, which is `"standard"` or `"auto"`.

With `variant="auto"`, the lead researcher picks these in its plan for each query, and they replace the values you passed:

| Setting | Range it can choose |
|---------|---------------------|
| Number of subagents | 1 to 10 |
| `max_loops` | 1 to 3 |
| `worker_search_rounds` | 1 to 3 |
| `exa_search_num_results` | 1 to 10 |
| `exa_search_max_characters` | 500 to 3000 |

A value outside its range is moved to the nearest limit. Models, token limits and reasoning effort stay as you set them.

```python
research = AdvancedResearch(variant="auto")
report = research.run("Compare solid-state battery timelines across carmakers")
```

### Methods

#### `run(task: str, img: Optional[str] = None, streaming_callback=None) -> Any`

Research the task and return the result in the format set by `output_type`. With `"final"` that is the cited report in Markdown, ending with a `## References` section.

`img` is an optional `https://` image URL or base64 image; the lead researcher sees it when planning.

```python
research = AdvancedResearch(max_loops=2)
report = research.run("How do solid-state batteries compare with lithium-ion in 2026?")
print(report)
usage = research.get_usage()
print(
    f"Total ${usage['total_cost_usd']:.4f} "
    f"(models ${usage['swarms_cost_usd']:.4f}, Exa ${usage['exa_cost_usd']:.4f})"
)
print(
    f"Tokens in/out: {usage['input_tokens']}/{usage['output_tokens']}"
)
```

Each call to `run()` starts a fresh session: the conversation, sources and usage are reset.

**Streaming.** Pass `streaming_callback` to follow a run while it is underway. It is called with one event per piece of text, a dict with `stage`, `agent_name` and `token`:

| `stage` | What arrives |
|---------|--------------|
| `plan` | The lead researcher's plan, token by token, as JSON |
| `search` | One line when the subagents start, and one line as each subagent finishes or fails. The subagents do not stream their text |
| `report` | The lead researcher's report, token by token, ending with its `needs_more_research` decision |
| `citations` | The citation pass, token by token. This is the final report |
| `references` | The `## References` section, as one event |

The `citations` and `references` tokens joined together are the report `run()` returns. With a reasoning model, the model's reasoning arrives in the same stage before its answer. With `max_loops` above 1, `plan`, `search` and `report` repeat for each round. If the report cites no sources, the citation pass is skipped and the `report` stage is the final report.

```python
def on_event(event):
    print(event["token"], end="", flush=True)

research.run("How do solid-state batteries differ from lithium-ion?", streaming_callback=on_event)
```

Subagents run in parallel threads, but events are delivered one at a time.

#### `get_usage() -> dict`

Return token and cost attribution for the current run:

| Field | Description |
|-------|-------------|
| `input_tokens` | Input tokens over every agent call, as the provider reported them (`Agent.usage`) |
| `output_tokens` | Output tokens over every agent call |
| `total_tokens` | `input_tokens + output_tokens` |
| `swarms_calls` | Number of agent calls |
| `swarms_cost_usd` | Estimated model cost: each call's tokens priced from the swarms model backend's price list, cached input at the cache-read rate. A model missing from the list counts as 0 |
| `exa_searches` | Number of Exa `/search` requests |
| `exa_results` | Total Exa results returned |
| `exa_cost_usd` | Estimated Exa cost (`auto` = $7/1k requests up to 10 results, +$1/1k per extra result) |
| `total_cost_usd` | `swarms_cost_usd + exa_cost_usd` |
| `calls` | Per-call list attributing each agent stage and each Exa search |

#### `step(task, img=None, previous_report=None, gaps=None) -> dict`

Run one research round (plan, search, report) without the citation pass. Returns:

```python
{
    "plan": {"complexity": "...", "strategy": "...", "subtasks": [...]},
    "report": "Markdown report with [n] citations",
    "needs_more_research": False,
    "gaps": [],
}
```

`run()` calls `step()` once per round. Use it directly to inspect or steer the rounds yourself.

#### `batched_run(tasks: List[str]) -> List[Any]`

Run each task in turn and return the results in order.

#### `get_output_methods() -> List[str]`

Return the accepted `output_type` values.

### Attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `conversation` | `Conversation` | The session history: the query, each plan, each subagent's findings, the final report |
| `sources` | `SourceRegistry` | Every source found, numbered; `sources.sources` is the list in citation order |
| `worker_results` | `List[dict]` | Each subagent's objective, findings, key facts, conflicts, searches, source numbers, confidence, cost and nested `usage` |
| `total_cost` | `float` | Combined estimated model + Exa search cost for the session in USD |
| `usage_tracker` | `UsageTracker` | Per-call agent and Exa usage; prefer `get_usage()` |
| `config` | `AdvancedResearchAdditionalConfig` | The settings the subagents use |

## Functions

All are in `advanced_research.main`.

### `swarms_agent(agent_name, system_prompt, task, model_name, max_tokens, img=None, max_loops=1, reasoning_effort=None, streaming_callback=None) -> (str, dict)`

Run one call of a fresh, stateless swarms `Agent` (no persistent memory, no autosave, no console output) and return its reply text and a usage dict (`input_tokens`, `output_tokens`, `total_tokens`, `total_cost`, `calls`). Any error from the model call is raised as `ResearchAPIError`.

### `exa_search(query, num_results, max_characters, search_type="auto") -> (List[dict], dict)`

Search Exa and return results as dicts with `url`, `title`, `published_date`, `text` and `highlights`, plus an estimated cost usage dict for that request.

### `run_agent(i, query, registry=None, config=schema) -> dict`

Run one search subagent. `query` is a question or a subtask dict with `objective`, `search_queries`, `output_format` and `boundaries`.

### `run_worker_agents(subtasks, registry=None, config=schema, verbose=False, streaming_callback=None) -> List[dict]`

Run one subagent per subtask in parallel. A subagent that fails returns its error in its result instead of failing the round.

### `execute_worker_search_agents(queries: List[str]) -> str`

Research each query with its own subagent and return the findings as one string.

### `create_director_agent(agent_name, model_name, task, img=None, max_loops=1, max_tokens=..., max_subagents=5, reasoning_effort=None, auto=False, streaming_callback=None) -> (dict, dict)`

Run the lead researcher's planning step and return the plan and its usage dict. If the reply has no usable plan, the query is researched as a single subtask.

### `build_references(report, registry) -> str`

Return a references list for the sources the report cites, in citation-number order. Citation numbers that are not in the registry are left out.

### `generate_id() -> str`

Return a session id like `AdvancedResearch-<uuid>-time-<YYYYMMDDHHMMSS>`.

### `create_json_file(data: dict, file_name: str) -> None`

Write `data` to a JSON file, merging into the file's existing object if it has one.


## Usage Tracking

Cost and usage tracking lives in `advanced_research.usage`. `UsageTracker`, `estimate_model_cost` and `estimate_exa_search_cost` can also be imported from `advanced_research`.

### `UsageTracker`

Thread-safe tracker for one run. `record_swarms(agent_name, usage, model_name=None, stage=None)` records an agent call, `record_exa(query, search_type, num_results_requested, num_results_returned, cost)` records an Exa search, `merge_worker(usage)` folds in a subagent's tracker summary, and `summary()` returns the totals that `get_usage()` reports.

### `estimate_model_cost(model_name, input_tokens, output_tokens, cached_tokens=0) -> float`

Estimate one call's cost in USD from the swarms model backend's price list. Cached input tokens are priced at the cache-read rate when the model has one. A model missing from the list returns `0.0`.

### `estimate_exa_search_cost(num_results, search_type="auto") -> float`

Estimate one Exa `/search` request's cost in USD: the base price for the search type (`EXA_SEARCH_BASE_PER_1K`, per 1k requests, covering up to 10 results) plus `EXA_EXTRA_RESULT_PER_1K` for each result above 10.
## Types and Enums

### Output types

| `output_type` | `run()` returns |
|---------------|-----------------|
| `"final"`, `"last"` | The cited report (Markdown string) |
| `"list"`, `"dict"` | The full history as a list of `{"role", "content", "timestamp"}` dicts |
| `"json"` | The full history as a JSON string |
| `"markdown"` | The full history as Markdown, one `###` section per message |
| `"all"`, `"str"`, `"string"` | The full history as `role: content` text |

### AdvancedResearchAdditionalConfig

```python
from advanced_research import AdvancedResearchAdditionalConfig

config = AdvancedResearchAdditionalConfig(
    worker_model_name="gpt-5.4-mini",
    worker_max_tokens=3000,
    exa_search_num_results=5,
    exa_search_max_characters=1500,
    worker_search_rounds=2,
    max_subagents=5,
)
```

| Field | Default | Description |
|-------|---------|-------------|
| `worker_model_name` | `"gpt-5.4-mini"` | Model for the subagents |
| `worker_max_tokens` | `3000` | Maximum output tokens per subagent call |
| `worker_reasoning_effort` | `None` | Reasoning effort for the subagents; `None` keeps the model's default |
| `exa_search_num_results` | `5` | Results per Exa search |
| `exa_search_max_characters` | `1500` | Page-text characters kept per result |
| `worker_search_rounds` | `2` | Search rounds per subagent: the planned queries, then follow-ups |
| `max_subagents` | `5` | Most subagents per research round |

The constructor's `worker_model_name`, `worker_max_tokens` and `worker_reasoning_effort` override the config's values.

### Schemas

`advanced_research/schemas.py` holds a Pydantic model for every input and output of a run. All of them can be imported from `advanced_research`. The run itself still passes plain dicts; validate one with `Model.model_validate(data)`.

| Model | What it describes |
|-------|-------------------|
| `AdvancedResearchConfig` | The `AdvancedResearch` constructor arguments, one field each |
| `AdvancedResearchAdditionalConfig` | Subagent and search settings (above) |
| `ResearchTask` | The arguments of `run()`: `task` and `img` |
| `Subtask` | One subagent's assignment: `objective`, `search_queries`, `output_format`, `boundaries` |
| `ResearchPlan` | The lead researcher's plan: `complexity`, `strategy`, `subtasks` |
| `SubagentFindings` | A subagent's reply each search round: findings, key facts, conflicts, follow-up queries, confidence, coverage |
| `ResearchDecision` | The `needs_more_research` and `gaps` block after each report |
| `SearchResult` | One Exa result, also stored as a numbered source |
| `AgentCallUsage` | Tokens and estimated cost of an agent call |
| `AgentCallRecord` | One agent call in the usage breakdown, with its agent, model and stage |
| `ExaSearchUsage` | One Exa search in the usage breakdown |
| `UsageSummary` | What `get_usage()` returns |
| `SubagentResult` | One subagent's result for its subtask |
| `StepResult` | What `step()` returns |
| `ConversationMessage` | One message in the run's history |
| `ResearchExport` | The JSON file `export_on=True` writes |

```python
from advanced_research import AdvancedResearch, UsageSummary

research = AdvancedResearch()
research.run("What changed in EU AI Act obligations this year?")
usage = UsageSummary.model_validate(research.get_usage())
print(usage.total_cost_usd)
```

## Configuration Examples

### Basic Research Setup

```python
from advanced_research import AdvancedResearch

research = AdvancedResearch()
print(research.run("What are the latest developments in quantum error correction?"))
```

### Advanced Multi-Loop Research

```python
from advanced_research import AdvancedResearch, AdvancedResearchAdditionalConfig

research = AdvancedResearch(
    director_model_name="claude-sonnet-5",
    max_loops=3,
    config=AdvancedResearchAdditionalConfig(
        worker_search_rounds=3,
        max_subagents=8,
        exa_search_num_results=8,
    ),
)
report = research.run("Compare national AI safety institutes: mandates, budgets and output so far")
```

More subagents, rounds and results mean more model calls and Exa searches, so a run costs more and takes longer.

### Batch Processing Setup

```python
research = AdvancedResearch(export_on=True)
reports = research.batched_run([
    "Latest advances in grid-scale energy storage",
    "Current state of autonomous trucking regulation",
])
```

### Custom Output Format

```python
research = AdvancedResearch(output_type="markdown")
history = research.run("What changed in EU AI Act obligations this year?")
```

## Error Handling

Model and Exa failures raise `advanced_research.main.ResearchAPIError`: for a model call it names the agent and model, for Exa it gives the status and response text.

- **Missing keys.** `EXA_API_KEY` not set raises `ResearchAPIError` naming the variable. A missing model provider key fails the agent call that needs it, raised as `ResearchAPIError`.
- **Retries.** Exa connection errors, 429s and 500, 502, 503 and 504 responses are retried up to 3 times with backoff. Model calls are retried by the swarms `Agent` itself (3 attempts, with backoff on rate limits).
- **A failing subagent** doesn't stop the run: its result carries the error and the report notes the gap.
- **A failing citation pass** keeps the report's existing citations.
- **Unparseable replies.** A plan with no usable subtasks falls back to one subtask for the whole query, and a subagent reply that isn't JSON is used as plain findings.

## Environment Variables

```bash
OPENAI_API_KEY="..."   # the key for each model provider you use: ANTHROPIC_API_KEY, GROQ_API_KEY, ...
EXA_API_KEY="..."      # https://dashboard.exa.ai/api-keys

# Optional
EXA_BASE_URL="https://api.exa.ai"
```

Models and token limits are constructor arguments on `AdvancedResearch` (and Exa search size is on `AdvancedResearchAdditionalConfig`), not environment variables. Any model name the swarms `Agent` accepts works for either role, such as `gpt-5.4-mini`, `claude-sonnet-5` or `groq/llama-3.3-70b-versatile`.

## File Outputs

With `export_on=True`, each run writes `examples/outputs/<id>.json`:

```json
{
  "id": "AdvancedResearch-...-time-20261108120000",
  "name": "Advanced Research",
  "description": "Advanced Research",
  "conversation_history": [{"role": "human", "content": "...", "timestamp": "..."}],
  "sources": [{"url": "...", "title": "...", "published_date": "...", "text": "...", "highlights": ["..."]}],
  "usage": {
    "input_tokens": 12000,
    "output_tokens": 4000,
    "total_tokens": 16000,
    "swarms_cost_usd": 0.0357,
    "exa_cost_usd": 0.007,
    "total_cost_usd": 0.0427,
    "calls": []
  },
  "total_cost_usd": 0.0427,
  "export_timestamp": "2026-11-08T12:00:30"
}
```
