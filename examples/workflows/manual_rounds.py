"""Drive the research rounds yourself with step().

step() runs one round (plan, parallel search, report) and returns the
plan, the report and the gaps the lead found. You can then decide what
the next round covers, including gaps of your own. step() skips the
citation pass that run() ends with, so this example adds the references
list itself.
"""

from advanced_research import AdvancedResearch
from advanced_research.main import build_references

task = "What are the current limitations of large language models?"
research = AdvancedResearch()

first = research.step(task)

print("Round 1 plan:", first["plan"]["complexity"])
for subtask in first["plan"]["subtasks"]:
    print(f"- {subtask['objective']}")
print("Gaps the lead found:", first["gaps"] or "none")

follow_up_gap = (
    "Which of these limitations have published mitigations, and how "
    "well do they work?"
)
gaps = first["gaps"] or [follow_up_gap]
second = research.step(
    task, previous_report=first["report"], gaps=gaps
)

report = second["report"]
references = build_references(report, research.sources)

print("\n" + report)
print("\n## References\n\n" + references)
print(f"\nCost: ${research.total_cost:.4f}")
