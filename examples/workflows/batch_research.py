"""Research several questions in a row with batched_run().

Each question is a separate session, so their sources and history never
mix. The reports come back in the order of the questions.
"""

from advanced_research import AdvancedResearch

questions = [
    "Latest advances in renewable energy storage",
    "Current state of autonomous vehicle technology",
    "Recent breakthroughs in cancer immunotherapy",
]

research = AdvancedResearch()
reports = research.batched_run(questions)

for question, report in zip(questions, reports):
    print(f"\n{'=' * 72}\n{question}\n{'=' * 72}")
    print(report)
