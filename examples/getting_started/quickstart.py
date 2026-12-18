"""Research one question and print the cited report.

Needs a model provider key (OPENAI_API_KEY for the default models) and
EXA_API_KEY, in the environment or a .env file.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch()

report = research.run(
    "What are the latest developments in quantum computing?"
)

print(report)
print(f"\nCost: ${research.total_cost:.4f}")
