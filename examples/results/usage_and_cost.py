"""See the tokens and cost of a run, call by call.

get_usage() totals the input and output tokens and the estimated cost of
every agent call and Exa search, and lists each one with the agent and
stage that made it. Model cost is estimated from the swarms price list;
Exa cost from Exa's published rates.
"""

from advanced_research import AdvancedResearch, UsageSummary

research = AdvancedResearch()
research.run(
    "What are the latest developments in solid-state batteries?"
)

usage = UsageSummary.model_validate(research.get_usage())

print("=== Totals ===")
print(f"Input tokens:  {usage.input_tokens}")
print(f"Output tokens: {usage.output_tokens}")
print(
    f"Agent calls:   {usage.swarms_calls}, "
    f"${usage.swarms_cost_usd:.4f}"
)
print(
    f"Exa searches:  {usage.exa_searches} "
    f"({usage.exa_results} results), ${usage.exa_cost_usd:.4f}"
)
print(f"Total:         ${usage.total_cost_usd:.4f}")

print("\n=== Per call ===")
for call in usage.calls:
    if call.service == "swarms":
        print(
            f"[agent] {call.agent_name} ({call.stage}) "
            f"{call.model_name} in={call.input_tokens} "
            f"out={call.output_tokens} ${call.total_cost:.6f}"
        )
    else:
        print(
            f"[exa]   {call.num_results_returned} results "
            f"${call.total_cost:.6f} {call.query!r}"
        )
