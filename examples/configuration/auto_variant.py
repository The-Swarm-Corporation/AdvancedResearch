from advanced_research import AdvancedResearch

QUERIES = [
    "What year was the Eiffel Tower completed?",
    (
        "Compare the main approaches to grid-scale energy storage: "
        "cost, efficiency, lifetime and deployment as of this year."
    ),
]

research = AdvancedResearch(variant="auto")

for query in QUERIES:
    report = research.run(query)

    plan = research.conversation.messages[1]["content"]
    usage = research.get_usage()

    print(f"\n{'=' * 72}\n{query}\n{'=' * 72}")
    print(
        f"The lead researcher chose {len(plan['subtasks'])} subagent(s), "
        f"max_loops={research.max_loops}, "
        f"worker_search_rounds={research.config.worker_search_rounds}, "
        f"exa_search_num_results={research.config.exa_search_num_results}, "
        f"exa_search_max_characters={research.config.exa_search_max_characters}"
    )
    print(
        f"{usage['swarms_calls']} agent calls, "
        f"{usage['exa_searches']} searches, "
        f"{len(research.sources.sources)} sources, "
        f"${usage['total_cost_usd']:.4f}\n"
    )
    print(report)
