"""Let the lead researcher run extra rounds for gaps it finds.

After each round the lead decides whether a gap would change the answer.
If one would, it plans a new round for just those gaps, up to max_loops
rounds; otherwise it stops early. The final report covers every round.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch(max_loops=3)

report = research.run(
    "What are the most promising approaches to achieving AGI, and "
    "what evidence supports each?"
)

rounds = sum(
    1
    for message in research.conversation.get_history()
    if message["role"] == research.director_agent_name
)

print(report)
print(f"\nResearch rounds run: {rounds} of {research.max_loops}")
print(f"Cost: ${research.total_cost:.4f}")
