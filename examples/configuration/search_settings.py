"""Tune how widely and deeply the subagents search.

AdvancedResearchAdditionalConfig sets how many subagents the lead
researcher may start, how many search rounds each one gets, and how many
Exa results and how much page text each search returns. More of each
means a more thorough report, and more model calls and searches to pay
for.
"""

from advanced_research import (
    AdvancedResearch,
    AdvancedResearchAdditionalConfig,
)

thorough = AdvancedResearchAdditionalConfig(
    max_subagents=6,
    worker_search_rounds=3,
    exa_search_num_results=8,
    exa_search_max_characters=2500,
)

research = AdvancedResearch(config=thorough)

report = research.run(
    "Compare the main approaches to grid-scale energy storage: "
    "cost, efficiency, lifetime and deployment as of this year."
)

usage = research.get_usage()

print(report)
print(
    f"\n{usage['swarms_calls']} agent calls, "
    f"{usage['exa_searches']} searches, "
    f"{len(research.sources.sources)} sources, "
    f"${usage['total_cost_usd']:.4f}"
)
