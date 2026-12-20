from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field
from swarms.utils.output_types import OutputType

DEFAULT_WORKER_MODEL_NAME = "gpt-5.4-mini"
DEFAULT_WORKER_MAX_TOKENS = 3000
DEFAULT_DIRECTOR_MODEL_NAME = "gpt-5.5"
DEFAULT_DIRECTOR_MAX_TOKENS = 4000
DEFAULT_EXA_SEARCH_NUM_RESULTS = 5
DEFAULT_EXA_SEARCH_MAX_CHARACTERS = 1500
DEFAULT_EXA_SEARCH_TYPE = "auto"

VARIANTS = ("standard", "auto")
# With variant="auto" the lead researcher picks each setting within (lowest, highest).
AUTO_SETTINGS = {
    "max_loops": (1, 3),
    "worker_search_rounds": (1, 3),
    "exa_search_num_results": (1, 10),
    "exa_search_max_characters": (500, 3000),
}
AUTO_MAX_SUBAGENTS = 10


OUTPUT_TYPES = list(get_args(OutputType))


class AdvancedResearchAdditionalConfig(BaseModel):
    """Settings for the search subagents."""

    worker_model_name: str = Field(
        default=DEFAULT_WORKER_MODEL_NAME,
        description="The model the search subagents use: any model name the swarms Agent accepts.",
    )
    worker_max_tokens: int = Field(
        default=DEFAULT_WORKER_MAX_TOKENS,
        description="The maximum number of output tokens for each subagent call.",
    )
    worker_reasoning_effort: str | None = Field(
        default=None,
        description="Reasoning effort for the subagents, such as low, medium or high. None keeps the model's default.",
    )
    exa_search_num_results: int = Field(
        default=DEFAULT_EXA_SEARCH_NUM_RESULTS,
        description="The number of results each Exa search returns.",
    )
    exa_search_max_characters: int = Field(
        default=DEFAULT_EXA_SEARCH_MAX_CHARACTERS,
        description="The maximum number of page-text characters kept per Exa result.",
    )
    worker_search_rounds: int = Field(
        default=2,
        ge=1,
        description="Rounds of search a subagent may run: the planned queries, then follow-ups it asks for.",
    )
    max_subagents: int = Field(
        default=5,
        ge=1,
        description="The most subagents the lead researcher may start in one research round.",
    )


class AdvancedResearchConfig(BaseModel):
    """The settings AdvancedResearch is built with, one field per
    constructor argument."""

    id: str | None = Field(
        default=None,
        description="Session id; a new one is generated when unset.",
    )
    name: str = Field(
        default="Advanced Research",
        description="Name of the research system.",
    )
    description: str = Field(
        default="Advanced Research",
        description="Description of the research system.",
    )
    worker_model_name: str = Field(
        default=DEFAULT_WORKER_MODEL_NAME,
        description="Model for the search subagents.",
    )
    worker_max_tokens: int = Field(
        default=DEFAULT_WORKER_MAX_TOKENS,
        description="Maximum output tokens per subagent call.",
    )
    director_agent_name: str = Field(
        default="Director-Agent",
        description="Name of the lead researcher.",
    )
    director_model_name: str = Field(
        default=DEFAULT_DIRECTOR_MODEL_NAME,
        description="Model for planning, the report and the citation pass.",
    )
    director_max_tokens: int = Field(
        default=DEFAULT_DIRECTOR_MAX_TOKENS,
        description="Maximum output tokens for the lead researcher's calls.",
    )
    director_reasoning_effort: str | None = Field(
        default=None,
        description="Reasoning effort for the lead researcher, such as low, medium or high. None keeps the model's default.",
    )
    worker_reasoning_effort: str | None = Field(
        default=None,
        description="Reasoning effort for the search subagents. None keeps the model's default.",
    )
    variant: Literal["standard", "auto"] = Field(
        default="standard",
        description="auto lets the lead researcher choose the number of subagents, the research rounds and the search settings for each query.",
    )
    director_max_loops: int = Field(
        default=1,
        ge=1,
        description="Agent loops for each lead researcher call.",
    )
    output_type: OutputType = Field(
        default="final",
        description="How run() returns the result.",
    )
    max_loops: int = Field(
        default=1,
        ge=1,
        description="Most research rounds; the lead stops early when no gap is worth another round.",
    )
    export_on: bool = Field(
        default=False,
        description="Save the session to examples/outputs/<id>.json.",
    )
    verbose: bool = Field(
        default=False,
        description="Print every agent reply as it arrives.",
    )
    config: AdvancedResearchAdditionalConfig | None = Field(
        default=None,
        description="Subagent and search settings.",
    )


class ResearchTask(BaseModel):
    """The arguments of one run() call."""

    task: str = Field(description="The research query.")
    img: str | None = Field(
        default=None,
        description="Optional image URL, file path or base64 image for planning.",
    )


class Subtask(BaseModel):
    """One subagent's assignment, written by the lead researcher."""

    model_config = ConfigDict(extra="allow")

    objective: str = Field(
        description="The one question the subagent answers."
    )
    search_queries: list[str] = Field(
        default_factory=list,
        description="Two or three web searches to start from.",
    )
    output_format: str | None = Field(
        default=None,
        description="What the subagent should return.",
    )
    boundaries: str | None = Field(
        default=None,
        description="What is out of scope for this subagent.",
    )


class ResearchPlan(BaseModel):
    """The lead researcher's plan for one research round."""

    model_config = ConfigDict(extra="allow")

    complexity: Literal["simple", "comparison", "complex"] = Field(
        description="How much effort the query needs."
    )
    strategy: str | None = Field(
        default=None,
        description="How the subtasks divide the query.",
    )
    subtasks: list[Subtask] = Field(
        description="One subtask per subagent."
    )
    settings: dict[str, int] | None = Field(
        default=None,
        description="The settings the lead researcher chose, when variant is auto.",
    )


class SubagentFindings(BaseModel):
    """What a search subagent returns after each search round."""

    model_config = ConfigDict(extra="allow")

    findings: str = Field(
        default="",
        description="Summary of what the sources say, with a [n] citation after every fact.",
    )
    key_facts: list[str] = Field(
        default_factory=list,
        description="One cited fact per item.",
    )
    conflicts: str = Field(
        default="",
        description="Conflicting claims between sources.",
    )
    follow_up_queries: list[str] = Field(
        default_factory=list,
        description="Narrower searches still needed.",
    )
    confidence_level: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="How well the sources answer the objective.",
    )
    coverage_assessment: (
        Literal["comprehensive", "partial", "preliminary"] | None
    ) = Field(
        default=None,
        description="How much of the objective the findings cover.",
    )


class ResearchDecision(BaseModel):
    """The decision the lead researcher appends to each report."""

    needs_more_research: bool = Field(
        default=False,
        description="Whether a gap would change the answer.",
    )
    gaps: list[str] = Field(
        default_factory=list,
        description="Each gap as a short research question.",
    )


class SearchResult(BaseModel):
    """One Exa search result, also kept as a numbered source."""

    url: str
    title: str = ""
    published_date: str = Field(
        default="", description="Publication date as YYYY-MM-DD."
    )
    text: str = Field(default="", description="Page text.")
    highlights: list[str] = Field(default_factory=list)


class AgentCallUsage(BaseModel):
    """Token counts and estimated cost of one or more agent calls."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    total_cost: float = Field(
        default=0.0, description="Estimated cost in USD."
    )
    calls: int = 1


class ExaSearchUsage(BaseModel):
    """What one Exa search returned and its estimated cost."""

    service: Literal["exa"] = "exa"
    query: str
    search_type: str = DEFAULT_EXA_SEARCH_TYPE
    num_results_requested: int
    num_results_returned: int
    total_cost: float = Field(description="Estimated cost in USD.")


class AgentCallRecord(AgentCallUsage):
    """One agent call in a run's usage breakdown."""

    service: Literal["swarms"] = "swarms"
    agent_name: str
    model_name: str | None = None
    stage: str | None = Field(
        default=None,
        description="plan, report, citations or search round n.",
    )


class UsageSummary(BaseModel):
    """Token and cost usage of a research run, as get_usage() returns
    it."""

    input_tokens: int
    output_tokens: int
    total_tokens: int
    swarms_calls: int = Field(description="Number of agent calls.")
    swarms_cost_usd: float = Field(
        description="Estimated model cost in USD."
    )
    exa_searches: int
    exa_results: int
    exa_cost_usd: float = Field(
        description="Estimated Exa cost in USD."
    )
    total_cost_usd: float
    calls: list[AgentCallRecord | ExaSearchUsage] = Field(
        default_factory=list,
        description="Every agent call and Exa search, in order.",
    )


class SubagentResult(BaseModel):
    """One search subagent's result for its subtask."""

    agent_name: str
    objective: str
    findings: str = ""
    key_facts: list[str] = Field(default_factory=list)
    conflicts: str = ""
    source_numbers: list[int] = Field(
        default_factory=list,
        description="The numbered sources the subagent was given.",
    )
    searches: list[str] = Field(
        default_factory=list, description="Every search it ran."
    )
    confidence_level: float | None = None
    coverage_assessment: str | None = None
    error: str | None = Field(
        default=None,
        description="Why the subagent failed, when it did.",
    )
    cost: float = Field(
        default=0.0, description="Estimated cost in USD."
    )
    usage: UsageSummary


class StepResult(BaseModel):
    """The result of one research round, as step() returns it."""

    plan: ResearchPlan
    report: str
    needs_more_research: bool
    gaps: list[str] = Field(default_factory=list)


class ConversationMessage(BaseModel):
    """One message in a run's history."""

    role: str = Field(
        description="human, the agent's name or Citation-Agent."
    )
    content: Any = Field(
        description="Text, the plan, or a subagent's findings."
    )
    timestamp: str = Field(description="ISO 8601 time it was added.")


class ResearchExport(BaseModel):
    """The JSON file a run writes when export_on is set."""

    id: str
    name: str
    description: str
    conversation_history: list[ConversationMessage]
    sources: list[SearchResult]
    usage: UsageSummary
    total_cost_usd: float
    export_timestamp: str
