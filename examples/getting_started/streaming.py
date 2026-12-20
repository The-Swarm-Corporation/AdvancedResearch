from advanced_research import AdvancedResearch

current_stage = None


def on_event(event: dict) -> None:
    global current_stage
    if event["stage"] != current_stage:
        current_stage = event["stage"]
        print(f"\n\n--- {current_stage} ---\n", flush=True)
    print(event["token"], end="", flush=True)


research = AdvancedResearch()

research.run(
    "How do solid-state batteries differ from lithium-ion?",
    streaming_callback=on_event,
)
