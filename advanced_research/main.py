"""AdvancedResearch: the orchestrator-worker research pattern from
Anthropic's "How we built our multi-agent research system", built on the
Swarms framework (https://github.com/kyegomez/swarms) for every agent and
Exa (https://exa.ai) for web search.

One research run:
1. The lead researcher plans the query and writes one subtask per search
   subagent, scaling the number of subagents to the query's complexity.
2. The subagents run in parallel. Each searches Exa, reads the results,
   records cited findings and asks for narrower follow-up searches until
   its objective is covered or its search rounds run out.
3. The lead researcher writes the report from the findings and decides
   whether gaps need another research round (up to ``max_loops``).
4. The citation agent checks every claim against the numbered source
   list, and the references section is built from the sources actually
   cited.

Every agent call is a swarms Agent that runs in this process and calls
the model provider directly, through the same model backend as the rest of
the framework, and every search is a single call to Exa's /search.
"""

import concurrent.futures
import json
import os
import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx
import orjson
from dotenv import load_dotenv
from loguru import logger
from swarms import Agent

from advanced_research.prompts import (
    get_citation_prompt,
    get_orchestrator_prompt,
    get_subagent_prompt,
    get_synthesis_prompt,
)
from advanced_research.schemas import (
    AUTO_MAX_SUBAGENTS,
    AUTO_SETTINGS,
    DEFAULT_DIRECTOR_MAX_TOKENS,
    DEFAULT_DIRECTOR_MODEL_NAME,
    DEFAULT_EXA_SEARCH_MAX_CHARACTERS,
    DEFAULT_EXA_SEARCH_NUM_RESULTS,
    DEFAULT_EXA_SEARCH_TYPE,
    DEFAULT_WORKER_MAX_TOKENS,
    DEFAULT_WORKER_MODEL_NAME,
    OUTPUT_TYPES,
    VARIANTS,
    AdvancedResearchAdditionalConfig,
)
from advanced_research.usage import (
    UsageTracker,
    agent_call_usage,
    coerce_usage,
    estimate_exa_search_cost,
)

load_dotenv()

EXA_BASE_URL = os.getenv("EXA_BASE_URL", "https://api.exa.ai").rstrip(
    "/"
)


_PRINT_LOCK = threading.Lock()


def _emit_agent_output(
    agent_name: str, content: Any, verbose: bool = False
) -> None:
    """Print an agent's output to the console when verbose is on.

    Uses a lock so parallel subagents do not interleave their lines.
    """
    if not verbose:
        return
    if isinstance(content, (dict, list)):
        body = json.dumps(content, indent=2, ensure_ascii=False)
    else:
        body = str(content).strip()
    with _PRINT_LOCK:
        print(
            f"\n{'=' * 72}\n[{agent_name}]\n{'=' * 72}\n{body}\n",
            flush=True,
        )


_STREAM_LOCK = threading.Lock()


def _stream(
    callback: Callable[[dict[str, str]], None] | None,
    stage: str,
    agent_name: str,
    token: str,
) -> None:
    """Send one streaming event to the caller's callback.

    Uses a lock so parallel subagents call it one at a time.

    Args:
        callback: The callback passed to run(), or None.
        stage: plan, search, report, citations or references.
        agent_name: The agent the text comes from.
        token: The text.
    """
    if callback is None or not token:
        return
    with _STREAM_LOCK:
        callback(
            {"stage": stage, "agent_name": agent_name, "token": token}
        )


def generate_id() -> str:
    """Return a unique id for a research session."""
    return f"AdvancedResearch-{uuid.uuid4()}-time-{datetime.now().strftime('%Y%m%d%H%M%S')}"


schema = AdvancedResearchAdditionalConfig()


class ResearchAPIError(RuntimeError):
    """A model call or an Exa request failed."""


def _post_json(
    service: str,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout: float = 120.0,
    attempts: int = 3,
) -> dict[str, Any]:
    """POST a JSON body and return the JSON response.

    Retries connection errors, 429s and 5xx responses with backoff.
    """
    for attempt in range(1, attempts + 1):
        try:
            response = httpx.post(
                url, headers=headers, json=body, timeout=timeout
            )
        except httpx.TransportError as error:
            if attempt == attempts:
                raise ResearchAPIError(
                    f"{service} request failed: {error}"
                ) from error
            time.sleep(2**attempt)
            continue

        status = response.status_code
        if status in (429, 500, 502, 503, 504) and attempt < attempts:
            time.sleep(2**attempt)
            continue
        if status >= 400:
            raise ResearchAPIError(
                f"{service} returned {status}: {response.text[:500]}"
            )
        return response.json()
    raise ResearchAPIError(f"{service} request failed")


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ResearchAPIError(
            f"{name} is not set. Add it to your environment or .env file."
        )
    return value


def swarms_agent(
    agent_name: str,
    system_prompt: str,
    task: str,
    model_name: str = DEFAULT_WORKER_MODEL_NAME,
    max_tokens: int = DEFAULT_WORKER_MAX_TOKENS,
    img: str | None = None,
    max_loops: int = 1,
    reasoning_effort: str | None = None,
    streaming_callback: Callable[[str], None] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Run one call of a swarms Agent.

    Each call builds a fresh, stateless Agent, so parallel subagents never
    share history and nothing is written to disk. The model provider's key
    is read from the environment, for example OPENAI_API_KEY or
    ANTHROPIC_API_KEY.

    Args:
        agent_name: Name of the agent.
        system_prompt: The agent's system prompt.
        task: The task for this call.
        model_name: Any model name the swarms Agent accepts.
        max_tokens: Maximum output tokens.
        img: Optional image URL, file path or base64 image.
        max_loops: Agent loops for this call.
        reasoning_effort: Reasoning effort, such as low, medium or high.
            None keeps the model's default.
        streaming_callback: Receives the reply's text as the model
            writes it, reasoning included.

    Returns:
        The agent's reply text and a usage dict with input_tokens,
        output_tokens, total_tokens, total_cost and calls.
    """
    agent = Agent(
        agent_name=agent_name,
        system_prompt=system_prompt,
        model_name=model_name,
        max_loops=max_loops,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        output_type="final",
        print_on=False,
        persistent_memory=False,
        autosave=False,
        context_compression=False,
    )
    try:
        reply = agent.run(
            task=task, img=img, streaming_callback=streaming_callback
        )
    except Exception as error:
        raise ResearchAPIError(
            f"{agent_name} ({model_name}) failed: {error}"
        ) from error

    if reply is None:
        text = ""
    elif isinstance(reply, str):
        text = reply
    else:
        text = json.dumps(reply, ensure_ascii=False)
    return text.strip(), agent_call_usage(model_name, agent.usage)


def exa_search(
    query: str,
    num_results: int = DEFAULT_EXA_SEARCH_NUM_RESULTS,
    max_characters: int = DEFAULT_EXA_SEARCH_MAX_CHARACTERS,
    search_type: str = DEFAULT_EXA_SEARCH_TYPE,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Search the web with Exa and return the results with page text.

    Args:
        query: The search query.
        num_results: Number of results to return.
        max_characters: Page-text characters to keep per result.
        search_type: Exa search type (default ``auto``).

    Returns:
        A list of result dicts and an Exa usage dict with the estimated
        cost for this request.
    """
    data = _post_json(
        "Exa",
        f"{EXA_BASE_URL}/search",
        {
            "x-api-key": _require_env("EXA_API_KEY"),
            "Content-Type": "application/json",
        },
        {
            "query": query,
            "numResults": num_results,
            "type": search_type,
            "contents": {
                "text": {"maxCharacters": max_characters},
                "highlights": {
                    "numSentences": 3,
                    "highlightsPerUrl": 2,
                },
            },
        },
        timeout=60.0,
    )
    results = [
        {
            "url": result.get("url", ""),
            "title": result.get("title") or "",
            "published_date": (result.get("publishedDate") or "")[
                :10
            ],
            "text": result.get("text") or "",
            "highlights": result.get("highlights") or [],
        }
        for result in data.get("results", [])
        if result.get("url")
    ]
    cost = estimate_exa_search_cost(num_results, search_type)
    usage = {
        "service": "exa",
        "query": query,
        "search_type": search_type,
        "num_results_requested": num_results,
        "num_results_returned": len(results),
        "total_cost": cost,
    }
    return results, usage


class SourceRegistry:
    """Numbers every source found during a run, shared by all subagents,
    so a citation like [3] means the same page everywhere."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ids: dict[str, int] = {}
        self.sources: list[dict[str, Any]] = []

    def add(self, result: dict[str, Any]) -> int:
        """Register a search result and return its citation number."""
        with self._lock:
            url = result["url"]
            if url not in self._ids:
                self.sources.append(result)
                self._ids[url] = len(self.sources)
            return self._ids[url]

    def get(self, number: int) -> dict[str, Any] | None:
        if 1 <= number <= len(self.sources):
            return self.sources[number - 1]
        return None

    def format(self, numbers: list[int]) -> str:
        """Render the given sources as numbered evidence for a prompt."""
        blocks = []
        for number in numbers:
            source = self.get(number)
            if source is None:
                continue
            date = (
                f" ({source['published_date']})"
                if source["published_date"]
                else ""
            )
            highlights = " ".join(source["highlights"])
            blocks.append(
                f"[{number}] {source['title']}{date}\n"
                f"URL: {source['url']}\n"
                f"Highlights: {highlights}\n"
                f"Text: {source['text']}"
            )
        return "\n\n".join(blocks)


def _parse_json(text: str) -> Any | None:
    """Parse the JSON object in a model reply, with or without code
    fences or surrounding prose."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    candidates = [fenced.group(1)] if fenced else []
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def _today() -> str:
    return datetime.now().strftime("%d %B %Y")


def _subtask_text(subtask: dict[str, Any]) -> str:
    lines = [
        f"Today's date: {_today()}",
        f"Objective: {subtask['objective']}",
    ]
    if subtask.get("output_format"):
        lines.append(f"Return: {subtask['output_format']}")
    if subtask.get("boundaries"):
        lines.append(f"Out of scope: {subtask['boundaries']}")
    return "\n".join(lines)


def _normalize_subtask(
    subtask: str | dict[str, Any],
) -> dict[str, Any]:
    if isinstance(subtask, str):
        return {"objective": subtask, "search_queries": [subtask]}
    objective = str(subtask.get("objective") or "").strip()
    queries = [
        str(query).strip()
        for query in subtask.get("search_queries") or []
        if str(query).strip()
    ] or [objective]
    return {
        **subtask,
        "objective": objective,
        "search_queries": queries,
    }


def run_agent(
    i: int,
    query: str | dict[str, Any],
    registry: SourceRegistry | None = None,
    config: AdvancedResearchAdditionalConfig = schema,
    verbose: bool = False,
) -> dict[str, Any]:
    """Run one search subagent on its subtask.

    Each round searches Exa for the round's queries in parallel, registers
    the results as numbered sources, and asks the subagent to record cited
    findings. The subagent can ask for narrower follow-up searches, which
    run in the next round, until its objective is covered or
    ``config.worker_search_rounds`` is reached.

    Args:
        i: Index of the subagent, used in its name.
        query: A research question, or a subtask dict with objective,
            search_queries, output_format and boundaries.
        registry: The run's shared source list. A new one is used if None.
        config: Subagent settings.
        verbose: Print each agent reply to the console.

    Returns:
        A dict with the subagent's objective, findings, key_facts,
        conflicts, the source numbers it was given, its confidence, cost
        in USD, and a nested usage breakdown (model calls + Exa).
    """
    registry = registry or SourceRegistry()
    subtask = _normalize_subtask(query)
    agent_name = f"Worker-Search-Agent-{i}"
    queries = subtask["search_queries"][:3]
    seen_queries: list[str] = []
    source_numbers: list[int] = []
    findings: dict[str, Any] = {}
    usage_tracker = UsageTracker()

    for round_number in range(1, config.worker_search_rounds + 1):
        queries = [q for q in queries if q not in seen_queries][:3]
        if not queries:
            break
        seen_queries.extend(queries)
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=len(queries)
        ) as pool:
            search_outputs = list(
                pool.map(
                    lambda q: exa_search(
                        q,
                        config.exa_search_num_results,
                        config.exa_search_max_characters,
                    ),
                    queries,
                )
            )
        for output in search_outputs:
            if (
                isinstance(output, tuple)
                and len(output) == 2
                and isinstance(output[1], dict)
            ):
                results, exa_usage = output
            else:
                results = list(output or [])
                exa_usage = {
                    "query": "",
                    "search_type": DEFAULT_EXA_SEARCH_TYPE,
                    "num_results_requested": config.exa_search_num_results,
                    "num_results_returned": len(results),
                    "total_cost": estimate_exa_search_cost(
                        config.exa_search_num_results
                    ),
                }
            usage_tracker.record_exa(
                exa_usage.get("query") or "",
                search_type=exa_usage.get("search_type")
                or DEFAULT_EXA_SEARCH_TYPE,
                num_results_requested=int(
                    exa_usage.get("num_results_requested")
                    or config.exa_search_num_results
                ),
                num_results_returned=int(
                    exa_usage.get("num_results_returned")
                    or len(results)
                ),
                cost=float(exa_usage.get("total_cost") or 0.0),
            )
            for result in results:
                number = registry.add(result)
                if number not in source_numbers:
                    source_numbers.append(number)

        previous = (
            f"\n\nYour findings from the previous round:\n{json.dumps(findings, ensure_ascii=False)}"
            if findings
            else ""
        )
        task = (
            f"{_subtask_text(subtask)}\n\n"
            f"Search round {round_number} of {config.worker_search_rounds}. "
            f"Searches run so far: {json.dumps(seen_queries, ensure_ascii=False)}"
            f"{previous}\n\n"
            f"Search results:\n\n{registry.format(source_numbers) or 'No results were found.'}"
        )
        for attempt in (1, 2):
            text, call_usage = swarms_agent(
                agent_name=agent_name,
                system_prompt=get_subagent_prompt(
                    "breadth_first", config.worker_search_rounds
                ),
                task=task,
                model_name=config.worker_model_name,
                max_tokens=config.worker_max_tokens,
                reasoning_effort=config.worker_reasoning_effort,
            )
            call_usage = coerce_usage(call_usage)
            usage_tracker.record_swarms(
                agent_name,
                call_usage,
                model_name=config.worker_model_name,
                stage=f"search round {round_number}",
            )
            _emit_agent_output(
                f"{agent_name} (search round {round_number})",
                text,
                verbose,
            )
            parsed = _parse_json(text)
            findings = (
                parsed
                if isinstance(parsed, dict)
                else {"findings": text, "follow_up_queries": []}
            )
            # An empty reply about real sources is usually a cut-off answer, so ask once more.
            if (
                findings.get("findings")
                or findings.get("key_facts")
                or not source_numbers
            ):
                break
            logger.warning(
                f"{agent_name} returned no findings from {len(source_numbers)} sources (attempt {attempt} of 2)"
            )
        queries = [
            str(q).strip()
            for q in findings.get("follow_up_queries") or []
            if str(q).strip()
        ]
        if findings.get("coverage_assessment") == "comprehensive":
            break

    usage = usage_tracker.summary()
    logger.info(
        f"{agent_name} finished with {len(source_numbers)} sources"
    )
    result = {
        "agent_name": agent_name,
        "objective": subtask["objective"],
        "findings": findings.get("findings", ""),
        "key_facts": findings.get("key_facts") or [],
        "conflicts": findings.get("conflicts") or "",
        "source_numbers": source_numbers,
        "searches": seen_queries,
        "confidence_level": findings.get("confidence_level"),
        "coverage_assessment": findings.get("coverage_assessment"),
        "cost": usage["total_cost_usd"],
        "usage": usage,
    }
    if source_numbers and not (
        result["findings"] or result["key_facts"]
    ):
        result["error"] = "returned no findings from its sources"
    return result


def run_worker_agents(
    subtasks: list[str | dict[str, Any]],
    registry: SourceRegistry | None = None,
    config: AdvancedResearchAdditionalConfig = schema,
    verbose: bool = False,
    streaming_callback: (
        Callable[[dict[str, str]], None] | None
    ) = None,
) -> list[dict[str, Any]]:
    """Run one search subagent per subtask, all in parallel, and return
    their results in subtask order. A subagent that fails is reported in
    its result instead of failing the whole round. With a
    streaming_callback, each subagent sends one event when it finishes.
    """
    registry = registry or SourceRegistry()

    def run(item: tuple[int, str | dict[str, Any]]):
        index, subtask = item
        try:
            result = run_agent(
                index, subtask, registry, config, verbose=verbose
            )
        except ResearchAPIError as error:
            logger.warning(f"Subagent {index} failed: {error}")
            result = {
                "agent_name": f"Worker-Search-Agent-{index}",
                "objective": _normalize_subtask(subtask)["objective"],
                "findings": "",
                "key_facts": [],
                "conflicts": "",
                "source_numbers": [],
                "searches": [],
                "error": str(error),
                "cost": 0.0,
                "usage": UsageTracker().summary(),
            }
        if streaming_callback is not None:
            sources = len(result.get("source_numbers") or [])
            outcome = (
                f"failed: {result['error']}"
                if result.get("error")
                else f"finished with {sources} sources"
            )
            _stream(
                streaming_callback,
                "search",
                result["agent_name"],
                f"{result['agent_name']} {outcome}\n",
            )
        return result

    if not subtasks:
        return []
    with concurrent.futures.ThreadPoolExecutor(
        max_workers=min(len(subtasks), config.max_subagents)
    ) as pool:
        return list(pool.map(run, enumerate(subtasks, start=1)))


def execute_worker_search_agents(queries: list[str]) -> str:
    """Research each query with its own search subagent, in parallel, and
    return their findings as one string.

    Args:
        queries: Research questions, one per subagent.

    Returns:
        The subagents' findings joined with blank lines.
    """
    results = run_worker_agents(queries)
    return "\n\n".join(
        f"{r['objective']}\n{r['findings']}" for r in results
    )


def create_director_agent(
    agent_name: str = "Director-Agent",
    model_name: str = DEFAULT_DIRECTOR_MODEL_NAME,
    task: str | None = None,
    img: str | None = None,
    max_loops: int = 1,
    max_tokens: int = DEFAULT_DIRECTOR_MAX_TOKENS,
    max_subagents: int = schema.max_subagents,
    reasoning_effort: str | None = None,
    auto: bool = False,
    streaming_callback: Callable[[str], None] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the lead researcher's planning step.

    Args:
        agent_name: Name of the lead researcher.
        model_name: Model for the lead researcher.
        task: The research query, plus any earlier report and gaps.
        img: Optional image URL, file path or base64 image.
        max_loops: Agent loops for the call.
        max_tokens: Maximum output tokens.
        max_subagents: Upper bound on subtasks.
        reasoning_effort: Reasoning effort for the call.
        auto: Also ask for the research settings, returned as the plan's
            settings.
        streaming_callback: Receives the plan's text as it is written.

    Returns:
        The research plan (complexity, strategy and subtasks) and the
        call's usage dict.
    """
    text, usage = swarms_agent(
        agent_name=agent_name,
        system_prompt=get_orchestrator_prompt(max_subagents, auto),
        task=task or "",
        model_name=model_name,
        max_tokens=max_tokens,
        img=img,
        max_loops=max_loops,
        reasoning_effort=reasoning_effort,
        streaming_callback=streaming_callback,
    )
    plan = _parse_json(text)
    if not isinstance(plan, dict) or not plan.get("subtasks"):
        logger.warning(
            "The lead researcher returned no usable plan; researching the query as one subtask."
        )
        plan = {
            "complexity": "simple",
            "strategy": "Research the query directly.",
            "subtasks": [{"objective": task or ""}],
        }
    plan["subtasks"] = [
        _normalize_subtask(subtask)
        for subtask in plan["subtasks"][:max_subagents]
        if isinstance(subtask, (str, dict))
    ]
    return plan, coerce_usage(usage)


def _split_report(text: str) -> tuple[str, bool, list[str]]:
    """Split the synthesis reply into the report and its trailing
    needs_more_research decision."""
    blocks = list(
        re.finditer(
            r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL
        )
    )
    if not blocks:
        return text.strip(), False, []
    last = blocks[-1]
    try:
        decision = json.loads(last.group(1))
    except json.JSONDecodeError:
        return text.strip(), False, []
    report = (text[: last.start()] + text[last.end() :]).strip()
    gaps = [
        str(g) for g in decision.get("gaps") or [] if str(g).strip()
    ]
    return report, bool(decision.get("needs_more_research")), gaps


def _cited_numbers(report: str) -> list[int]:
    numbers: list[int] = []
    for match in re.finditer(r"\[(\d+)\]", report):
        number = int(match.group(1))
        if number not in numbers:
            numbers.append(number)
    return numbers


def build_references(report: str, registry: SourceRegistry) -> str:
    """Return a Markdown references list for the sources the report
    cites, in citation-number order. Unknown numbers are left out."""
    lines = []
    for number in sorted(_cited_numbers(report)):
        source = registry.get(number)
        if source is None:
            continue
        title = source["title"] or source["url"]
        date = (
            f", {source['published_date']}"
            if source["published_date"]
            else ""
        )
        lines.append(f"[{number}] {title}{date}. {source['url']}")
    return "\n".join(lines)


class Conversation:
    """The run's message history: the query, the plan, each subagent's
    findings and each report."""

    def __init__(self, name: str = "conversation") -> None:
        self.name = name
        self.messages: list[dict[str, Any]] = []

    def add(self, role: str, content: Any) -> None:
        self.messages.append(
            {
                "role": role,
                "content": content,
                "timestamp": datetime.now().isoformat(),
            }
        )

    def get_final_message(self) -> Any | None:
        return self.messages[-1]["content"] if self.messages else None

    def get_history(self) -> list[dict[str, Any]]:
        return list(self.messages)

    def format(self, output_type: str) -> Any:
        """Return the history in one of OUTPUT_TYPES."""
        if output_type in ("final", "last"):
            return self.get_final_message()
        if output_type in ("list", "dict"):
            return self.get_history()
        if output_type == "json":
            return json.dumps(
                self.get_history(), indent=2, ensure_ascii=False
            )

        def text(content: Any) -> str:
            return (
                content
                if isinstance(content, str)
                else json.dumps(content, indent=2, ensure_ascii=False)
            )

        if output_type == "markdown":
            return "\n\n".join(
                f"### {m['role']}\n\n{text(m['content'])}"
                for m in self.messages
            )
        return "\n\n".join(
            f"{m['role']}: {text(m['content'])}"
            for m in self.messages
        )


def create_json_file(data: dict, file_name: str) -> None:
    """Write data to a JSON file, merging it into the file's existing
    object if there is one."""
    data_to_write = data
    if os.path.exists(file_name):
        try:
            with open(file_name, "rb") as f:
                existing_data = orjson.loads(f.read())
        except Exception:
            existing_data = {}
        if isinstance(existing_data, dict):
            existing_data.update(data)
            data_to_write = existing_data

    with open(file_name, "wb") as f:
        f.write(
            orjson.dumps(data_to_write, option=orjson.OPT_INDENT_2)
        )


class AdvancedResearch:
    """Multi-agent web research on the Swarms framework and Exa.

    Attributes:
        id: Unique identifier for the research session.
        name: Name of the research system.
        description: Description of the research system.
        worker_model_name: Model for the search subagents.
        worker_max_tokens: Maximum output tokens per subagent call.
        director_agent_name: Name of the lead researcher.
        director_model_name: Model for the lead researcher,
            the report and the citation pass.
        director_max_tokens: Maximum output tokens for those calls.
        director_reasoning_effort: Reasoning effort for the lead
            researcher, such as low, medium or high. None keeps the
            model's default.
        worker_reasoning_effort: Reasoning effort for the subagents.
        variant: "standard" uses the settings as given. "auto" lets
            the lead researcher choose, for each query, how many
            subagents to start, max_loops, worker_search_rounds,
            exa_search_num_results and exa_search_max_characters.
        output_type: How run() returns the result; see OUTPUT_TYPES.
        max_loops: Most research rounds; the lead researcher stops early
            when the report has no gaps worth another round.
        export_on: Save the session to examples/outputs/<id>.json.
        director_max_loops: Agent loops for each lead researcher call.
        verbose: Print every agent reply to the console as it arrives.
        config: Subagent and search settings.
        conversation: The session's message history.
        sources: The registry of every source found.
        usage_tracker: Per-call Swarms and Exa usage for the session.
        total_cost: Combined model + Exa cost of the session in USD.
    """

    def __init__(
        self,
        id: str | None = None,
        name: str = "Advanced Research",
        description: str = "Advanced Research",
        worker_model_name: str = DEFAULT_WORKER_MODEL_NAME,
        director_agent_name: str = "Director-Agent",
        director_model_name: str = DEFAULT_DIRECTOR_MODEL_NAME,
        director_max_tokens: int = DEFAULT_DIRECTOR_MAX_TOKENS,
        output_type: str = "final",
        max_loops: int = 1,
        export_on: bool = False,
        director_max_loops: int = 1,
        worker_max_tokens: int = DEFAULT_WORKER_MAX_TOKENS,
        verbose: bool = False,
        config: AdvancedResearchAdditionalConfig | None = None,
        director_reasoning_effort: str | None = None,
        worker_reasoning_effort: str | None = None,
        variant: str = "standard",
    ):
        if output_type not in OUTPUT_TYPES:
            raise ValueError(
                f"output_type must be one of {OUTPUT_TYPES}, got {output_type!r}"
            )
        if variant not in VARIANTS:
            raise ValueError(
                f"variant must be one of {VARIANTS}, got {variant!r}"
            )
        self.id = id or generate_id()
        self.name = name
        self.description = description
        self.worker_model_name = worker_model_name
        self.worker_max_tokens = worker_max_tokens
        self.director_agent_name = director_agent_name
        self.director_model_name = director_model_name
        self.director_max_tokens = director_max_tokens
        self.director_reasoning_effort = director_reasoning_effort
        self.variant = variant
        self.output_type = output_type
        self.max_loops = max_loops
        self.export_on = export_on
        self.director_max_loops = director_max_loops
        self.verbose = verbose
        self._streaming_callback = None
        self.config = (config or schema).model_copy(
            update={
                "worker_model_name": worker_model_name,
                "worker_max_tokens": worker_max_tokens,
                "worker_reasoning_effort": worker_reasoning_effort,
            }
        )
        self._reset()

    def _reset(self) -> None:
        self.conversation = Conversation(
            name=f"conversation-{self.id}"
        )
        self.sources = SourceRegistry()
        self.worker_results: list[dict[str, Any]] = []
        self.usage_tracker = UsageTracker()

    @property
    def total_cost(self) -> float:
        """Combined model + Exa search cost for the current run."""
        return float(self.get_usage()["total_cost_usd"])

    def get_usage(self) -> dict[str, Any]:
        """Return token and cost usage for the current research run.

        Includes agent input/output tokens and estimated model cost, Exa search
        cost (``auto`` search pricing), and a per-call ``calls`` list that
        attributes each agent reply and Exa search.
        """
        return self.usage_tracker.summary()

    def _stage_callback(
        self, stage: str
    ) -> Callable[[str], None] | None:
        """Return a callback that sends the lead researcher's text as
        events of one stage, or None when the run is not streaming."""
        callback = self._streaming_callback
        if callback is None:
            return None
        return lambda token: _stream(
            callback, stage, self.director_agent_name, token
        )

    def _director(
        self,
        system_prompt: str,
        task: str,
        max_tokens: int,
        stage: str = "director",
    ) -> str:
        text, usage = swarms_agent(
            agent_name=self.director_agent_name,
            system_prompt=system_prompt,
            task=task,
            model_name=self.director_model_name,
            max_tokens=max_tokens,
            max_loops=self.director_max_loops,
            reasoning_effort=self.director_reasoning_effort,
            streaming_callback=self._stage_callback(stage),
        )
        self.usage_tracker.record_swarms(
            self.director_agent_name,
            usage,
            model_name=self.director_model_name,
            stage=stage,
        )
        _emit_agent_output(
            f"{self.director_agent_name} ({stage})",
            text,
            self.verbose,
        )
        return text

    def _plan(
        self,
        task: str,
        report: str | None,
        gaps: list[str],
        img: str | None,
    ) -> dict[str, Any]:
        planning_task = (
            f"Today's date: {_today()}\nResearch query: {task}"
        )
        if report:
            planning_task += (
                f"\n\nPrevious report:\n{report}\n\nGaps to research:\n"
                + "\n".join(f"- {gap}" for gap in gaps)
            )
        auto = self.variant == "auto"
        plan, usage = create_director_agent(
            agent_name=self.director_agent_name,
            model_name=self.director_model_name,
            task=planning_task,
            img=img,
            max_loops=self.director_max_loops,
            max_tokens=self.director_max_tokens,
            max_subagents=(
                AUTO_MAX_SUBAGENTS
                if auto
                else self.config.max_subagents
            ),
            reasoning_effort=self.director_reasoning_effort,
            auto=auto,
            streaming_callback=self._stage_callback("plan"),
        )
        if auto:
            self._apply_auto_settings(plan.get("settings"))
        self.usage_tracker.record_swarms(
            self.director_agent_name,
            usage,
            model_name=self.director_model_name,
            stage="plan",
        )
        _emit_agent_output(
            f"{self.director_agent_name} (plan)",
            plan,
            self.verbose,
        )
        return plan

    def _apply_auto_settings(self, chosen: Any) -> None:
        """Apply the settings the lead researcher chose, each kept
        within AUTO_SETTINGS. A missing or unreadable one is left as
        it was."""
        settings = {"max_subagents": AUTO_MAX_SUBAGENTS}
        for name, (low, high) in AUTO_SETTINGS.items():
            try:
                settings[name] = max(
                    low, min(int(chosen[name]), high)
                )
            except (KeyError, TypeError, ValueError):
                continue
        self.max_loops = settings.pop("max_loops", self.max_loops)
        self.config = self.config.model_copy(update=settings)
        logger.info(
            f"Auto settings: max_loops={self.max_loops}, {settings}"
        )

    def _synthesize(
        self, task: str, previous_report: str | None
    ) -> tuple[str, bool, list[str]]:
        findings = []
        for result in self.worker_results:
            if result.get("error"):
                findings.append(
                    f"## {result['objective']}\nThis subagent failed: {result['error']}"
                )
                continue
            facts = "\n".join(f"- {f}" for f in result["key_facts"])
            conflicts = (
                f"\nConflicts: {result['conflicts']}"
                if result["conflicts"]
                else ""
            )
            findings.append(
                f"## {result['objective']}\n{result['findings']}\n{facts}{conflicts}"
            )
        previous = (
            f"\n\nYour previous report, which your new report replaces:\n{previous_report}"
            if previous_report
            else ""
        )
        text = self._director(
            get_synthesis_prompt(),
            f"Today's date: {_today()}\nOriginal query: {task}{previous}\n\nSubagent findings:\n\n"
            + "\n\n".join(findings),
            self.director_max_tokens,
            stage="report",
        )
        return _split_report(text)

    def _cite(self, report: str) -> str:
        # Only the sources the report or the findings cite, so the prompt stays small.
        cited_text = report + "".join(
            result["findings"] + " ".join(result["key_facts"])
            for result in self.worker_results
        )
        numbers = [
            n
            for n in sorted(_cited_numbers(cited_text))
            if self.sources.get(n)
        ]
        if not numbers:
            return report
        try:
            cited = self._director(
                get_citation_prompt(),
                f"Report:\n\n{report}\n\nSource list:\n\n{self.sources.format(numbers)}",
                self.director_max_tokens,
                stage="citations",
            )
        except ResearchAPIError as error:
            logger.warning(
                f"Citation pass failed, keeping the synthesis citations: {error}"
            )
            cited = report
        return cited.strip() or report

    def step(
        self,
        task: str | None,
        img: str | None = None,
        previous_report: str | None = None,
        gaps: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run one research round: plan, search in parallel, write the
        report.

        Args:
            task: The research query.
            img: Optional image URL, file path or base64 image for planning.
            previous_report: The report from the previous round, if any.
            gaps: Gaps the previous round asked to research.

        Returns:
            A dict with the plan, the report, needs_more_research and gaps.
        """
        plan = self._plan(task, previous_report, gaps or [], img)
        self.conversation.add(self.director_agent_name, plan)

        _stream(
            self._streaming_callback,
            "search",
            self.director_agent_name,
            f"\nRunning {len(plan['subtasks'])} search subagents\n",
        )
        results = run_worker_agents(
            plan["subtasks"],
            self.sources,
            self.config,
            verbose=self.verbose,
            streaming_callback=self._streaming_callback,
        )
        for result in results:
            self.usage_tracker.merge_worker(result.get("usage"))
            self.conversation.add(
                result["agent_name"],
                {
                    key: result[key]
                    for key in (
                        "objective",
                        "findings",
                        "key_facts",
                        "conflicts",
                        "searches",
                        "error",
                    )
                    if result.get(key)
                },
            )
        self.worker_results.extend(results)

        report, needs_more, new_gaps = self._synthesize(
            task, previous_report
        )
        return {
            "plan": plan,
            "report": report,
            "needs_more_research": needs_more,
            "gaps": new_gaps,
        }

    def run(
        self,
        task: str | None = None,
        img: str | None = None,
        streaming_callback: (
            Callable[[dict[str, str]], None] | None
        ) = None,
        **kwargs: Any,
    ) -> Any:
        """Research the task and return the cited report.

        Runs up to max_loops research rounds. After each round the lead
        researcher decides whether gaps need another round. The final
        report then goes through the citation pass and gets a references
        section built from the sources it cites.

        Args:
            task: The research query.
            img: Optional image URL, file path or base64 image.
            streaming_callback: Called with one event per piece of
                text while the run is underway. Each event is a dict
                with stage, agent_name and token. The lead researcher
                streams the plan, the report and the citation pass.
                The search subagents do not stream; each sends one
                event when it finishes.

        Returns:
            The result in the format set by output_type: the final report
            for "final", the full history for the others.
        """
        if task is None:
            raise ValueError(
                "task argument is required to run AdvancedResearch"
            )
        self._reset()
        self._streaming_callback = streaming_callback
        self.conversation.add("human", task)

        report: str | None = None
        gaps: list[str] = []
        loop_num = 0
        # A while loop, because variant="auto" sets max_loops in the first plan.
        while loop_num < self.max_loops:
            loop_num += 1
            logger.info(f"Starting research loop {loop_num}")
            round_result = self.step(task, img, report, gaps)
            report = round_result["report"]
            gaps = round_result["gaps"]
            logger.info(
                f"Completed research loop {loop_num}/{self.max_loops}"
            )
            if not round_result["needs_more_research"] or not gaps:
                break

        cited = self._cite(report or "")
        references = build_references(cited, self.sources)
        final_report = (
            f"{cited}\n\n## References\n\n{references}"
            if references
            else cited
        )
        if references:
            _stream(
                streaming_callback,
                "references",
                "Citation-Agent",
                f"\n\n## References\n\n{references}",
            )
        self._streaming_callback = None
        self.conversation.add("Citation-Agent", final_report)
        _emit_agent_output(
            "Citation-Agent (final report)",
            final_report,
            self.verbose,
        )
        usage = self.get_usage()
        logger.info(
            f"Research finished: {len(self.sources.sources)} sources, "
            f"${usage['total_cost_usd']:.4f} total "
            f"(Swarms ${usage['swarms_cost_usd']:.4f}, "
            f"Exa ${usage['exa_cost_usd']:.4f})"
        )

        if self.export_on:
            self._export_conversation()
        return self.conversation.format(self.output_type)

    def batched_run(self, tasks: list[str]) -> list[Any]:
        """Research each task in turn and return the results in order."""
        return [self.run(task) for task in tasks]

    def _export_conversation(self) -> None:
        """Save the session to examples/outputs/<id>.json."""
        output_file = f"examples/outputs/{self.id}.json"
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        usage = self.get_usage()
        create_json_file(
            {
                "id": self.id,
                "name": self.name,
                "description": self.description,
                "conversation_history": self.conversation.get_history(),
                "sources": self.sources.sources,
                "usage": usage,
                "total_cost_usd": usage["total_cost_usd"],
                "export_timestamp": datetime.now().isoformat(),
            },
            output_file,
        )
        logger.info(f"Conversation exported to {output_file}")

    def get_output_methods(self) -> list[str]:
        """Return the output_type values run() accepts."""
        return list(OUTPUT_TYPES)
