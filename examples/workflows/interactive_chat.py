"""Ask research questions in the terminal, with follow-ups.

Every run() starts a fresh session, so a follow-up question would not
know what came before. This chat passes the previous report along with
each new question as context, so follow-ups like "which of those is
cheapest?" work. Press Enter on an empty line to quit.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch()
previous_report = None

while True:
    try:
        question = input("\nResearch question: ").strip()
    except EOFError:
        break
    if not question:
        break

    task = question
    if previous_report:
        task = (
            f"{question}\n\nEarlier research in this chat, for "
            f"context:\n{previous_report}"
        )

    previous_report = research.run(task)

    print(f"\n{previous_report}")
    print(f"\nCost of this answer: ${research.total_cost:.4f}")
