# AdvancedResearch Examples

Every script is self-contained, prints what it produces, and runs from the repository root.

## Setup

```bash
uv sync                      # or: pip install advanced-research
cp .env.example .env         # then add your keys
```

You need a key for your model provider (`OPENAI_API_KEY` for the default models, `ANTHROPIC_API_KEY` for Claude, and so on) and `EXA_API_KEY` for web search.

```bash
uv run python examples/getting_started/quickstart.py
```

## Layout

```
examples/
├── getting_started/   # The first run, and watching the agents work
├── configuration/     # Models, search depth, output formats
├── workflows/         # Research rounds, batches, interactive chat
├── results/           # Exporting sessions, usage and cost
├── use_cases/         # Domain examples
└── outputs/           # Where export_on=True writes session JSON
```

## Getting started

| Example | What it shows |
|---------|---------------|
| [`quickstart.py`](getting_started/quickstart.py) | Research one question and print the cited report |
| [`watch_the_agents.py`](getting_started/watch_the_agents.py) | Print every agent's reply as it arrives (verbose=True) |
| [`streaming.py`](getting_started/streaming.py) | Stream the plan, the report and the citation pass token by token (streaming_callback) |

## Configuration

| Example | What it shows |
|---------|---------------|
| [`choose_models.py`](configuration/choose_models.py) | Models for the lead and the subagents: OpenAI, Claude or mixed presets |
| [`search_settings.py`](configuration/search_settings.py) | How many subagents, search rounds and Exa results (AdvancedResearchAdditionalConfig) |
| [`auto_variant.py`](configuration/auto_variant.py) | Let the lead choose the subagents, research rounds and search settings for each query (variant="auto") |
| [`reasoning_effort.py`](configuration/reasoning_effort.py) | Set how much the lead and the subagents reason (director_reasoning_effort, worker_reasoning_effort) |
| [`output_formats.py`](configuration/output_formats.py) | One run rendered as the report, a message list, JSON and Markdown |

## Workflows

| Example | What it shows |
|---------|---------------|
| [`multi_round_research.py`](workflows/multi_round_research.py) | Let the lead run extra rounds for the gaps it finds (max_loops) |
| [`manual_rounds.py`](workflows/manual_rounds.py) | Drive each round yourself with step() and choose the gaps |
| [`batch_research.py`](workflows/batch_research.py) | Research several questions in a row with batched_run() |
| [`interactive_chat.py`](workflows/interactive_chat.py) | Ask questions in the terminal, with follow-ups that build on the last answer |

## Results

| Example | What it shows |
|---------|---------------|
| [`export_session.py`](results/export_session.py) | Save a session to JSON and load it back with ResearchExport |
| [`usage_and_cost.py`](results/usage_and_cost.py) | Tokens and cost of every agent call and Exa search |

## Use cases

| Example | What it shows |
|---------|---------------|
| [`financial_research.py`](use_cases/financial_research.py) | Compare companies for an investment thesis |
| [`medical_research.py`](use_cases/medical_research.py) | Review the clinical evidence on treatments |

## Notes

- Every `run()` starts a fresh session. To build on an earlier answer, pass it along with the next question, as `workflows/interactive_chat.py` does.
- Each run makes several model calls and Exa searches. The examples print what a run cost; `configuration/search_settings.py` and `workflows/multi_round_research.py` cost more than the rest.
- `configuration/choose_models.py` takes a preset name: `openai` (the default), `claude` or `mixed`.
- `use_cases/` reports are research summaries, not financial or medical advice.
