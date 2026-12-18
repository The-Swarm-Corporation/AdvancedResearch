"""Pick the models for the lead researcher and the search subagents.

The lead researcher plans, writes the report and checks citations, so it
benefits from a stronger model. The subagents read search results, so a
fast, cheap model works well. Any model name the swarms Agent accepts
works, and each provider needs its own key: OPENAI_API_KEY,
ANTHROPIC_API_KEY, GEMINI_API_KEY and so on.

Run with a preset name, for example: python choose_models.py claude
"""

import sys

from advanced_research import AdvancedResearch

PRESETS = {
    "openai": {
        "director_model_name": "gpt-5.5",
        "worker_model_name": "gpt-5.4-mini",
    },
    "claude": {
        "director_model_name": "claude-sonnet-5",
        "worker_model_name": "claude-haiku-4-5",
    },
    "mixed": {
        "director_model_name": "claude-sonnet-5",
        "worker_model_name": "gpt-5.4-mini",
    },
}

preset = sys.argv[1] if len(sys.argv) > 1 else "openai"
if preset not in PRESETS:
    sys.exit(f"Choose a preset: {', '.join(PRESETS)}")

research = AdvancedResearch(
    **PRESETS[preset],
    director_max_tokens=4000,
    worker_max_tokens=3000,
)

report = research.run(
    "What are the most effective treatments for Type 2 diabetes?"
)

print(report)
print(f"\nPreset: {preset} {PRESETS[preset]}")
print(f"Cost: ${research.total_cost:.4f}")
