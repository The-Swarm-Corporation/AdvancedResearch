import sys
import time

from advanced_research import AdvancedResearch

worker_effort = sys.argv[1] if len(sys.argv) > 1 else "low"

research = AdvancedResearch(
    director_reasoning_effort="medium",
    worker_reasoning_effort=worker_effort,
)

started = time.time()
report = research.run(
    "What are the main causes of the decline in honeybee colonies, "
    "and how strong is the evidence for each?"
)
seconds = time.time() - started

usage = research.get_usage()

print(report)
print(
    f"\nSubagent reasoning effort: {worker_effort}. "
    f"{usage['output_tokens']} output tokens, "
    f"${usage['total_cost_usd']:.4f}, {seconds:.0f} seconds"
)
