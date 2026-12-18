"""Print every agent's reply as the research runs.

With verbose on, the console shows the lead researcher's plan, each
subagent's findings per search round, the draft report, the citation pass
and the final report, so you can see how the system works.
"""

from advanced_research import AdvancedResearch

research = AdvancedResearch(verbose=True)

research.run("How do solid-state batteries differ from lithium-ion?")
