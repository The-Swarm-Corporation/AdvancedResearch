
# Advanced Multi-Agent Research

![Anthropic Multi-Agent Architecture](img.png)


[![PyPI version](https://img.shields.io/pypi/v/advanced-research?style=for-the-badge&logo=pypi&logoColor=white&color=3670A0)](https://pypi.org/project/advanced-research/)
[![Downloads](https://img.shields.io/pypi/dm/advanced-research?style=for-the-badge&logo=pypi&logoColor=white&color=3670A0)](https://pypi.org/project/advanced-research/)
[![Python](https://img.shields.io/pypi/pyversions/advanced-research?style=for-the-badge&logo=python&logoColor=white&color=3670A0)](https://pypi.org/project/advanced-research/)
[![License: MIT](https://img.shields.io/github/license/The-Swarm-Corporation/AdvancedResearch?style=for-the-badge&color=3670A0)](https://github.com/The-Swarm-Corporation/AdvancedResearch/blob/main/LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/The-Swarm-Corporation/AdvancedResearch?style=for-the-badge&logo=github&logoColor=white&color=181717)](https://github.com/The-Swarm-Corporation/AdvancedResearch/stargazers)
[![Discord](https://img.shields.io/badge/Discord-Join-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/EamjgSaEQf)

An implementation of the orchestrator-worker pattern from Anthropic's ["How we built our multi-agent research system"](https://www.anthropic.com/research/multi-agent-research-system), built on the [Swarms framework](https://github.com/kyegomez/swarms) and [Exa](https://exa.ai) search. A lead researcher plans the query, parallel search subagents research each part with Exa, the lead writes the report and decides whether gaps need another round, and a citation agent checks every claim against the sources.

**[Read the paper (PDF)](https://github.com/The-Swarm-Corporation/AdvancedResearch/blob/main/paper/advanced_research.pdf)**


## Installation

```bash
pip3 install -U advanced-research

# uv pip install -U advanced-research
```

## Environment Variables

```bash
OPENAI_API_KEY="your_openai_api_key_here"   # or ANTHROPIC_API_KEY, GROQ_API_KEY, ...
EXA_API_KEY="your_exa_api_key_here"         # https://dashboard.exa.ai/api-keys
```

Models and token limits are set on `AdvancedResearch(...)`, not via environment variables. Any model name the swarms `Agent` accepts works for either role, such as `gpt-5.4-mini`, `claude-sonnet-5` or `groq/llama-3.3-70b-versatile`; set the key for each provider you use.

## Quick Start

### Basic Usage

```python
from advanced_research import AdvancedResearch

# Initialize the research system
research_system = AdvancedResearch(
    name="AI Research Team",
    description="Specialized AI research system",
    director_model_name="gpt-5.5",      # lead researcher, report, citations
    worker_model_name="gpt-5.4-mini",   # search subagents
    director_max_tokens=4000,
    worker_max_tokens=3000,
    max_loops=1,
    verbose=True,  # print every agent reply to the console
)

# Run research and get results
result = research_system.run(
    "What are the latest developments in quantum computing?"
)
print(result)
print(research_system.get_usage())  # tokens + Swarms/Exa costs
```

### With Export Functionality

```python
from advanced_research import AdvancedResearch

# Initialize with export enabled
research_system = AdvancedResearch(
    name="Quantum Computing Research",
    description="Research team focused on quantum computing advances",
    max_loops=1,
    export_on=True,  # Enable JSON export
)

# Run research - will automatically export to JSON file
research_system.run(
    "What are the latest developments in quantum computing?"
)
# Results will be saved to a timestamped JSON file
```

### Advanced Configuration

```python
from advanced_research import AdvancedResearch

# Initialize with custom settings
research_system = AdvancedResearch(
    name="Medical Research Team",
    description="Specialized medical research system",
    director_model_name="claude-sonnet-5",  # any swarms Agent model
    worker_model_name="gpt-5.4-mini",
    director_max_tokens=4000,
    max_loops=2,  # up to 2 research rounds; the lead stops early if there are no gaps
    output_type="all",  # Include full conversation history
    export_on=True,
)

# Run research with image input (if applicable)
result = research_system.run(
    "What are the most effective treatments for Type 2 diabetes?",
    img=None  # Optional image input
)
```

### Batch Processing Multiple Queries

```python
from advanced_research import AdvancedResearch

# Initialize the system
research_system = AdvancedResearch(
    name="Batch Research System",
    max_loops=1,
    export_on=True,
)

# Process multiple research tasks
tasks = [
    "Latest advances in renewable energy storage",
    "Current state of autonomous vehicle technology",
    "Recent breakthroughs in cancer immunotherapy"
]

# Run batch processing
research_system.batched_run(tasks)
```

### Using Different Output Formats

```python
from advanced_research import AdvancedResearch

# Initialize with specific output type
research_system = AdvancedResearch(
    name="Research System",
    output_type="json",  # "final" (report), "all", "list", "json", "markdown"
    export_on=False,  # Get results directly instead of exporting
)

# Run research and get formatted output
result = research_system.run(
    "What are the key challenges in AGI development?"
)

# Check available output methods
available_formats = research_system.get_output_methods()
print(f"Available output formats: {available_formats}")
```

## Documentation

### Python package

For the full reference, examples, and advanced usage:

**[View Full Package Documentation →](DOCS.md)**

| Task | Code | Documentation |
|------|------|---------------|
| **Basic Research** | `AdvancedResearch().run("query")` | [Basic Usage →](DOCS.md#basic-research-setup) |
| **Export Results** | `AdvancedResearch(export_on=True)` | [Export Config →](DOCS.md#configuration-examples) |
| **Batch Processing** | `system.batched_run([queries])` | [Batch Processing →](DOCS.md#batch-processing-setup) |
| **Custom Models** | `AdvancedResearch(director_model_name="claude-sonnet-5")` | [Advanced Config →](DOCS.md#advanced-multi-loop-research) |
| **Output Formats** | `AdvancedResearch(output_type="json")` | [Output Types →](DOCS.md#types-and-enums) |

### Hosted API

Advanced Research also runs as an endpoint on the Swarms API, on premium plans. It takes a `SWARMS_API_KEY` and chooses the models for you:

**[View Hosted API Documentation →](https://docs.swarms.ai/docs/documentation/capabilities/advanced-research)**

| Topic | What it covers | Documentation |
|-------|----------------|---------------|
| **API Key** | Get and set up a Swarms API key | [API Key Setup →](https://docs.swarms.ai/docs/documentation/getting-started/api-key-setup) |
| **Start a Job** | `POST /v1/advanced-research/completions` and its request fields | [Start a Job →](https://docs.swarms.ai/docs/documentation/capabilities/advanced-research#start-a-job) |
| **Streaming** | Receive the plan, report and citations as server-sent events | [Streaming →](https://docs.swarms.ai/docs/documentation/capabilities/advanced-research#streaming-sse) |
| **Get the Result** | `GET /v1/advanced-research/completions/{job_id}` | [Fetch or Wait →](https://docs.swarms.ai/docs/documentation/capabilities/advanced-research#fetch-or-wait-for-the-result) |
| **Python Example** | Start a job, wait for it and print the report | [Python Example →](https://docs.swarms.ai/docs/documentation/capabilities/advanced-research#python-example) |
| **Pricing** | What a run costs, by tokens and searches | [Pricing →](https://docs.swarms.ai/docs/documentation/capabilities/advanced-research#pricing) |
| **Past Jobs** | Look up a finished job by its id | [Job Lookup →](https://docs.swarms.ai/docs/documentation/capabilities/job_lookup) |
| **Other Architectures** | The other multi-agent systems on the API | [Architectures →](https://docs.swarms.ai/docs/documentation/multi-agent/available-architectures) |
| **Docs for Agents** | Give a coding agent the docs through MCP or `llms.txt` | [Docs MCP →](https://docs.swarms.ai/docs/documentation/clients/swarms-docs-mcp) |

## Examples

Ready-to-run examples, grouped by what they show:

| Example | What it shows |
|---------|---------------|
| [`examples/getting_started/quickstart.py`](examples/getting_started/quickstart.py) | Research one question and print the cited report |
| [`examples/getting_started/watch_the_agents.py`](examples/getting_started/watch_the_agents.py) | Print every agent's reply as it arrives (verbose=True) |
| [`examples/getting_started/streaming.py`](examples/getting_started/streaming.py) | Stream the plan, the report and the citation pass token by token (streaming_callback) |
| [`examples/configuration/choose_models.py`](examples/configuration/choose_models.py) | Models for the lead and the subagents: OpenAI, Claude or mixed presets |
| [`examples/configuration/search_settings.py`](examples/configuration/search_settings.py) | How many subagents, search rounds and Exa results (AdvancedResearchAdditionalConfig) |
| [`examples/configuration/auto_variant.py`](examples/configuration/auto_variant.py) | Let the lead choose the subagents, research rounds and search settings for each query (variant="auto") |
| [`examples/configuration/reasoning_effort.py`](examples/configuration/reasoning_effort.py) | Set how much the lead and the subagents reason (director_reasoning_effort, worker_reasoning_effort) |
| [`examples/configuration/output_formats.py`](examples/configuration/output_formats.py) | One run rendered as the report, a message list, JSON and Markdown |
| [`examples/workflows/multi_round_research.py`](examples/workflows/multi_round_research.py) | Let the lead run extra rounds for the gaps it finds (max_loops) |
| [`examples/workflows/manual_rounds.py`](examples/workflows/manual_rounds.py) | Drive each round yourself with step() and choose the gaps |
| [`examples/workflows/batch_research.py`](examples/workflows/batch_research.py) | Research several questions in a row with batched_run() |
| [`examples/workflows/interactive_chat.py`](examples/workflows/interactive_chat.py) | Ask questions in the terminal, with follow-ups that build on the last answer |
| [`examples/results/export_session.py`](examples/results/export_session.py) | Save a session to JSON and load it back with ResearchExport |
| [`examples/results/usage_and_cost.py`](examples/results/usage_and_cost.py) | Tokens and cost of every agent call and Exa search |
| [`examples/use_cases/financial_research.py`](examples/use_cases/financial_research.py) | Compare companies for an investment thesis |
| [`examples/use_cases/medical_research.py`](examples/use_cases/medical_research.py) | Review the clinical evidence on treatments |

```bash
uv run python examples/getting_started/quickstart.py
uv run python examples/configuration/choose_models.py claude
uv run python examples/workflows/interactive_chat.py
```

**[View All Examples →](examples/README.md)**

## Architecture

```
                         [Research query]
                                │
                                ▼
          ┌───────────────────────────────────────────┐
          │  Lead researcher (swarms Agent)           │
          │  judges complexity, writes 1-N subtasks   │
          └───────────────────────────────────────────┘
                                │ subtasks, in parallel
          ┌─────────────────────┼─────────────────────┐
          ▼                     ▼                     ▼
   ┌─────────────┐       ┌─────────────┐       ┌─────────────┐
   │ Subagent 1  │       │ Subagent 2  │       │ Subagent N  │
   │ Exa search  │       │ Exa search  │       │ Exa search  │
   │   ↓         │       │   ↓         │       │   ↓         │
   │ findings +  │       │ findings +  │       │ findings +  │
   │ follow-ups  │       │ follow-ups  │       │ follow-ups  │
   └─────────────┘       └─────────────┘       └─────────────┘
          └─────────────────────┼─────────────────────┘
                                ▼ cited findings [n]
          ┌───────────────────────────────────────────┐
          │  Lead researcher (swarms Agent)           │
          │  writes the report, lists any gaps        │──── gaps? another round
          └───────────────────────────────────────────┘     (up to max_loops)
                                │
                                ▼
          ┌───────────────────────────────────────────┐
          │  Citation agent (swarms Agent)            │
          │  checks every claim against the sources   │
          └───────────────────────────────────────────┘
                                │
                                ▼
                 [Report + references from cited sources]
```

### Workflow

1. **Plan.** The lead researcher judges the query's complexity and writes one subtask per subagent.
2. **Search.** Subagents run in parallel. Each runs its searches on Exa in parallel, reads the results, and records findings that cite numbered sources. If something important is missing, it asks for narrower searches in another round (`worker_search_rounds`, default 2).
3. **Report.** The lead researcher writes the report from all findings and decides whether gaps need another research round.
4. **Cite.** The citation agent checks each claim against the source text and fixes or removes unsupported citations. A references section is added for the sources the report cites.

A typical one-round run with the defaults takes 20 to 60 seconds and costs a few cents in model usage, plus Exa's per-search price.


### Key Features

| Feature | Description |
|---------|-------------|
| **Orchestrator-worker architecture** | A lead researcher plans the query and writes one subtask per search subagent, each with an objective, search queries, an output format and boundaries so subagents don't overlap. |
| **Effort scaled to the query** | The lead uses 1 subagent for a simple fact, 2 to 4 for a comparison and up to `max_subagents` for open-ended research, following Anthropic's scaling rules. |
| **Iterative Exa search** | Each subagent searches Exa, reads the page text and highlights, records cited findings and asks for narrower follow-up searches until its objective is covered. |
| **Research rounds** | After each round the lead decides whether gaps would change the answer, and plans another round for just those gaps, up to `max_loops`. |
| **Verified citations** | Every source gets one number shared by all agents. The citation agent checks each claim against the source text, and the references list is built from the sources the report actually cites. |
| **Built on the Swarms framework** | Every agent is a stateless swarms `Agent` running in your process, with any model swarms supports. Nothing is written to disk unless you export the session. |
| **Cost tracking** | `research.get_usage()` reports input/output tokens, estimated model cost, estimated Exa search cost, and a per-call breakdown. `research.total_cost` is their sum. |
| **Export and output formats** | JSON export of the full session and its sources, and output as the final report, the full history, JSON or Markdown. |

## Contributing

This implementation is part of the open-source Swarms ecosystem. We welcome contributions!

1. Fork the [repository](https://github.com/The-Swarm-Corporation/AdvancedResearch)
2. Create a feature branch (`git checkout -b feature/amazing-research-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-research-feature`)
5. Open a Pull Request

### Development Setup with uv

```bash
# Clone and setup development environment
git clone https://github.com/The-Swarm-Corporation/AdvancedResearch.git
cd AdvancedResearch

# Create .venv with the locked dependencies and the dev tools
uv sync --group dev

# Run the offline tests (no API keys needed)
uv run pytest

# Setup environment variables
cp .env.example .env
# Edit .env with your API keys
```

## License

This project is licensed under the MIT License. See the [LICENSE](https://github.com/The-Swarm-Corporation/AdvancedResearch/blob/main/LICENSE) file for details.

## Citation

If you use this work in your research, please cite both the original paper and this implementation:

```bibtex
@misc{hadfield2025multiagent,
  title        = {How we built our multi-agent research system},
  author       = {Hadfield, Jeremy and Zhang, Barry and Lien, Kenneth and Scholz, Florian and Fox, Jeremy and Ford, Daniel},
  year         = {2025},
  month        = jun,
  day          = {13},
  howpublished = {Anthropic Engineering Blog},
  url          = {https://www.anthropic.com/research/multi-agent-research-system},
  note         = {Describes Anthropic's orchestrator--worker multi-agent Research system}
}

@software{advancedresearch2025,
  title        = {AdvancedResearch: An Open-Source Multi-Agent Research System},
  author       = {Gomez, Kye and More, Harshal, The Swarms Corporation},
  year         = {2025},
  url          = {https://github.com/The-Swarm-Corporation/AdvancedResearch},
  note         = {Open-source implementation of Anthropic's multi-agent research system on the Swarms framework and Exa}
}

@software{swarms_framework,
  title        = {Swarms: An Open-Source Multi-Agent Framework},
  author       = {Gomez, Kye},
  year         = {2023},
  url          = {https://github.com/kyegomez/swarms}
}
```

