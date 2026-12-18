"""Get the result as a report, a message list, JSON or Markdown.

output_type sets what run() returns. The session's history stays on
research.conversation after the run, so one run can be rendered in every
other format too, without researching again.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch(output_type="final")

report = research.run(
    "What are the latest developments in quantum cryptography?"
)

print("=== final: the cited report ===")
print(report[:400], "...\n")

messages = research.conversation.format("list")
print("=== list: one dict per message ===")
for message in messages:
    print(f"- {message['role']} at {message['timestamp']}")

print("\n=== json: the history as a JSON string ===")
print(research.conversation.format("json")[:300], "...\n")

print("=== markdown: one section per message ===")
print(research.conversation.format("markdown")[:300], "...\n")

print("All output types:", research.get_output_methods())
