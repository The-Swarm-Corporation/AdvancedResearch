"""Review the evidence on a medical question.

Asks for treatments with the strength of evidence behind each, and lets
the lead researcher run a second round for gaps. The citation pass
checks every claim against its source. The report is research, not
medical advice.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch(
    name="Medical Research Team",
    description="Reviews clinical evidence on treatments.",
    max_loops=2,
)

report = research.run(
    "What are the most effective treatments for Type 2 diabetes, and "
    "what do recent clinical trials report about each one's "
    "effectiveness and side effects?"
)

print(report)
print(f"\nCost: ${research.total_cost:.4f}")
