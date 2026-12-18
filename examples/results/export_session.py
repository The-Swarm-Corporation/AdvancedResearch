"""Save a whole research session to a JSON file and read it back.

With export_on, each run writes examples/outputs/<session id>.json,
relative to the folder you run from. The file holds the conversation,
every source found, and the usage and cost. ResearchExport describes its
shape, so it can be loaded and checked with Pydantic.
"""

from pathlib import Path

from advanced_research import AdvancedResearch, ResearchExport

research = AdvancedResearch(export_on=True)
research.run("What are the latest developments in renewable energy?")

path = Path("examples/outputs") / f"{research.id}.json"
session = ResearchExport.model_validate_json(path.read_text())

print(f"Saved to {path.resolve()}")
print(f"Messages: {len(session.conversation_history)}")
print(f"Sources:  {len(session.sources)}")
for number, source in enumerate(session.sources[:5], start=1):
    print(f"  [{number}] {source.title or source.url}")
print(f"Cost:     ${session.total_cost_usd:.4f}")
