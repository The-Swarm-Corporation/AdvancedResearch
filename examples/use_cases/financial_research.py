"""Compare companies for an investment thesis.

A comparison question like this one gets several subagents, one per
angle, and up to two research rounds to fill gaps. The report is
research, not investment advice.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch(
    name="Financial Research Team",
    description="Researches public companies and markets.",
    max_loops=2,
)

report = research.run(
    "Which large energy companies are investing most in AI? For each, "
    "summarise what they are investing in, how much, and what results "
    "they have reported."
)

print(report)
print(f"\nCost: ${research.total_cost:.4f}")
