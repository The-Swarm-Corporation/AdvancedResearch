"""Offline tests for advanced_research.main. The swarms Agent and Exa are
replaced with fakes, so no keys or network are needed."""

import inspect
import json
from typing import ClassVar

import httpx
import pytest

import advanced_research.main as m
from advanced_research import usage as usage_tracking
from advanced_research.main import (
    AdvancedResearch,
    AdvancedResearchAdditionalConfig,
    ResearchAPIError,
    SourceRegistry,
    _parse_json,
    _split_report,
    build_references,
    create_json_file,
    estimate_exa_search_cost,
    execute_worker_search_agents,
    generate_id,
    run_agent,
)
from advanced_research.prompts import (
    get_citation_prompt,
    get_orchestrator_prompt,
    get_subagent_prompt,
    get_synthesis_prompt,
)
from advanced_research.schemas import (
    AdvancedResearchConfig,
    ResearchExport,
    StepResult,
    SubagentResult,
    UsageSummary,
)


def make_result(url, title="Title", text="Page text"):
    return {
        "url": url,
        "title": title,
        "published_date": "2026-01-02",
        "text": text,
        "highlights": [text[:20]],
    }


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "exa-test")


def test_generate_id_is_unique_and_timestamped():
    first, second = generate_id(), generate_id()
    assert first != second
    assert first.startswith("AdvancedResearch-")
    assert len(first.split("-time-")[1]) == 14


def test_each_instance_gets_its_own_id():
    assert AdvancedResearch().id != AdvancedResearch().id


def test_verbose_prints_agent_outputs(monkeypatch, capsys):
    fake_pipeline(monkeypatch, ["Report [1]"])
    AdvancedResearch(max_loops=1, verbose=True).run("query")
    out = capsys.readouterr().out
    assert "[Director-Agent (plan)]" in out
    assert "[Worker-Search-Agent-1 (search round 1)]" in out
    assert "[Director-Agent (report)]" in out
    assert "[Director-Agent (citations)]" in out
    assert "[Citation-Agent (final report)]" in out


def test_verbose_off_is_silent(monkeypatch, capsys):
    fake_pipeline(monkeypatch, ["Report [1]"])
    AdvancedResearch(max_loops=1, verbose=False).run("query")
    assert "[Director-Agent" not in capsys.readouterr().out


def test_create_json_file_merges_into_existing_object(tmp_path):
    path = tmp_path / "out.json"
    create_json_file({"a": 1}, str(path))
    create_json_file({"b": 2}, str(path))
    assert json.loads(path.read_text()) == {"a": 1, "b": 2}


def test_parse_json_reads_fenced_and_bare_objects():
    assert _parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert _parse_json('Here it is: {"b": [1, 2]} done') == {
        "b": [1, 2]
    }
    assert _parse_json("no json here") is None


def test_split_report_reads_the_trailing_decision():
    text = 'Report [1]\n\n```json\n{"needs_more_research": true, "gaps": ["g1"]}\n```'
    assert _split_report(text) == ("Report [1]", True, ["g1"])
    assert _split_report("Report only") == ("Report only", False, [])


def test_source_registry_numbers_each_url_once():
    registry = SourceRegistry()
    assert registry.add(make_result("https://a")) == 1
    assert registry.add(make_result("https://b")) == 2
    assert registry.add(make_result("https://a")) == 1
    assert "[2] Title (2026-01-02)" in registry.format([2])


def test_references_list_only_known_cited_sources():
    registry = SourceRegistry()
    registry.add(make_result("https://a", "A"))
    registry.add(make_result("https://b", "B"))
    references = build_references("x [2] y [9] z [2]", registry)
    assert references == "[2] B, 2026-01-02. https://b"


class FakeAgent:
    """Stands in for swarms.Agent: records its settings, returns a reply."""

    built: ClassVar[list] = []
    reply = "the answer"

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.usage = {
            "input_tokens": 1000,
            "output_tokens": 200,
            "cached_tokens": 400,
            "total_tokens": 1200,
        }
        FakeAgent.built.append(self)

    def run(self, task, img=None, streaming_callback=None):
        self.task, self.img = task, img
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


PRICES = {
    "priced": {
        "input_cost_per_token": 1e-6,
        "output_cost_per_token": 1e-5,
        "cache_read_input_token_cost": 1e-7,
    },
    "no-cache-rate": {
        "input_cost_per_token": 1e-6,
        "output_cost_per_token": 1e-5,
    },
}


def fake_model_info(model_name):
    if model_name not in PRICES:
        raise KeyError(model_name)
    return PRICES[model_name]


@pytest.fixture
def fake_agent(monkeypatch):
    FakeAgent.built = []
    FakeAgent.reply = "the answer"
    monkeypatch.setattr(m, "Agent", FakeAgent)
    monkeypatch.setattr(
        usage_tracking.llm_backend, "get_model_info", fake_model_info
    )
    return FakeAgent


def test_swarms_agent_runs_a_stateless_agent_and_prices_its_usage(
    fake_agent,
):
    text, usage = m.swarms_agent(
        "Planner",
        "sys",
        "task",
        model_name="priced",
        max_tokens=50,
        img="chart.png",
        reasoning_effort="low",
    )
    agent = fake_agent.built[0]
    assert text == "the answer"
    assert (agent.task, agent.img) == ("task", "chart.png")
    assert agent.kwargs["agent_name"] == "Planner"
    assert agent.kwargs["system_prompt"] == "sys"
    assert agent.kwargs["model_name"] == "priced"
    assert agent.kwargs["max_tokens"] == 50
    assert agent.kwargs["reasoning_effort"] == "low"
    assert agent.kwargs["persistent_memory"] is False
    assert agent.kwargs["autosave"] is False
    assert agent.kwargs["print_on"] is False
    assert usage["input_tokens"] == 1000
    assert usage["output_tokens"] == 200
    assert usage["total_tokens"] == 1200
    assert usage["calls"] == 1
    assert usage["total_cost"] == pytest.approx(
        600 * 1e-6 + 400 * 1e-7 + 200 * 1e-5
    )


@pytest.mark.parametrize(
    "model_name, cached, expected",
    [
        ("priced", 0, 1000 * 1e-6 + 200 * 1e-5),
        ("priced", 400, 600 * 1e-6 + 400 * 1e-7 + 200 * 1e-5),
        ("no-cache-rate", 400, 1000 * 1e-6 + 200 * 1e-5),
        ("unknown-model", 0, 0.0),
    ],
)
def test_estimate_model_cost(
    fake_agent, model_name, cached, expected
):
    assert usage_tracking.estimate_model_cost(
        model_name, 1000, 200, cached
    ) == pytest.approx(expected)


def test_agent_failure_is_a_research_error(fake_agent):
    fake_agent.reply = RuntimeError("provider down")
    with pytest.raises(
        ResearchAPIError, match="Planner.*provider down"
    ):
        m.swarms_agent("Planner", "sys", "task")


def test_exa_rate_limit_is_retried(monkeypatch):
    responses = iter(
        [
            httpx.Response(429),
            httpx.Response(200, json={"results": []}),
        ]
    )
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        m.httpx, "post", lambda *a, **k: next(responses)
    )
    assert m.exa_search("query")[0] == []


def test_missing_exa_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("EXA_API_KEY")
    with pytest.raises(ResearchAPIError, match="EXA_API_KEY"):
        m.exa_search("query")


def test_exa_search_requests_text_and_parses_results(monkeypatch):
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, body=json)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://a",
                        "title": "A",
                        "publishedDate": "2026-03-04T00:00:00Z",
                        "text": "body",
                        "highlights": ["h"],
                    },
                    {"title": "no url"},
                ]
            },
        )

    monkeypatch.setattr(m.httpx, "post", fake_post)
    results, usage = m.exa_search(
        "query", num_results=3, max_characters=200
    )
    assert sent["url"].endswith("/search")
    assert sent["headers"]["x-api-key"] == "exa-test"
    assert sent["body"]["numResults"] == 3
    assert sent["body"]["type"] == "auto"
    assert sent["body"]["contents"]["text"]["maxCharacters"] == 200
    assert results == [
        {
            "url": "https://a",
            "title": "A",
            "published_date": "2026-03-04",
            "text": "body",
            "highlights": ["h"],
        }
    ]
    assert usage["total_cost"] == pytest.approx(
        estimate_exa_search_cost(3, "auto")
    )
    assert usage["num_results_returned"] == 1


def test_estimate_exa_search_cost_auto_and_extras():
    assert estimate_exa_search_cost(5, "auto") == pytest.approx(0.007)
    assert estimate_exa_search_cost(10, "auto") == pytest.approx(
        0.007
    )
    assert estimate_exa_search_cost(20, "auto") == pytest.approx(
        0.017
    )
    assert estimate_exa_search_cost(5, "lite") == pytest.approx(0.004)


def test_subagent_runs_follow_up_searches_then_stops(monkeypatch):
    searches, prompts = [], []
    monkeypatch.setattr(
        m,
        "exa_search",
        lambda q, n, c: searches.append(q)
        or [make_result(f"https://{len(searches)}")],
    )
    replies = iter(
        [
            '{"findings": "partial [1]", "follow_up_queries": ["narrow"], "coverage_assessment": "partial"}',
            '{"findings": "full [1][2]", "key_facts": ["f [2]"], "follow_up_queries": ["more"], "coverage_assessment": "comprehensive"}',
        ]
    )
    monkeypatch.setattr(
        m,
        "swarms_agent",
        lambda **k: prompts.append(k["task"]) or (next(replies), 0.5),
    )
    config = AdvancedResearchAdditionalConfig(worker_search_rounds=3)
    result = run_agent(
        1,
        {"objective": "obj", "search_queries": ["broad"]},
        SourceRegistry(),
        config,
    )
    assert searches == ["broad", "narrow"]
    assert result["findings"] == "full [1][2]"
    assert result["source_numbers"] == [1, 2]
    # 2 Swarms calls at $0.5 + 2 Exa auto searches at $0.007
    assert result["cost"] == pytest.approx(1.014)
    assert result["usage"]["swarms_cost_usd"] == pytest.approx(1.0)
    assert result["usage"]["exa_searches"] == 2
    assert "Search round 2 of 3" in prompts[1]


def test_execute_worker_search_agents_returns_text(monkeypatch):
    monkeypatch.setattr(
        m,
        "run_agent",
        lambda i, q, registry, config, verbose=False: {
            "objective": q,
            "findings": f"found {i}",
        },
    )
    assert (
        execute_worker_search_agents(["q1", "q2"])
        == "q1\nfound 1\n\nq2\nfound 2"
    )


def fake_pipeline(monkeypatch, synthesis_replies):
    """Fake Exa and every agent call for a full run."""
    monkeypatch.setattr(
        m,
        "exa_search",
        lambda q, n, c: [make_result(f"https://{q}")],
    )
    calls = []
    synthesis = iter(synthesis_replies)

    def fake_agent(agent_name, system_prompt, task, **kwargs):
        calls.append(agent_name)
        if "Lead Researcher in a multi-agent" in system_prompt:
            return (
                (
                    '{"complexity": "comparison", "subtasks": ['
                    '{"objective": "o1", "search_queries": ["s1"]},'
                    '{"objective": "o2", "search_queries": ["s2"]}]}'
                ),
                0.1,
            )
        if "Research Subagent" in system_prompt:
            return (
                '{"findings": "fact [1]", "coverage_assessment": "comprehensive"}',
                0.1,
            )
        if "final research report" in system_prompt:
            return next(synthesis), 0.1
        return "Cited report [2] and [1] and [7]", 0.1

    monkeypatch.setattr(m, "swarms_agent", fake_agent)
    return calls


def test_run_returns_a_cited_report_with_references(monkeypatch):
    fake_pipeline(monkeypatch, ["Report [1]"])
    research = AdvancedResearch(max_loops=1)
    report = research.run("query")
    assert report.startswith("Cited report [2] and [1] and [7]")
    references = report.split("## References")[1]
    # Source numbers depend on which parallel worker finishes first.
    assert "https://s1" in references
    assert "https://s2" in references
    assert "[1]" in references and "[2]" in references
    assert "[7]" not in references
    usage = research.get_usage()
    # plan + 2 workers + report + citations = 5 Swarms calls at $0.1
    assert usage["swarms_cost_usd"] == pytest.approx(0.5)
    assert usage["exa_searches"] == 2
    assert usage["exa_cost_usd"] == pytest.approx(0.014)
    assert research.total_cost == pytest.approx(0.514)
    assert usage["total_cost_usd"] == research.total_cost
    assert any(call["service"] == "exa" for call in usage["calls"])
    assert any(call.get("stage") == "plan" for call in usage["calls"])


def test_run_stops_when_the_lead_finds_no_gaps(monkeypatch):
    calls = fake_pipeline(
        monkeypatch,
        [
            'R1\n```json\n{"needs_more_research": false, "gaps": []}\n```',
            "unused",
        ],
    )
    AdvancedResearch(max_loops=3).run("query")
    assert calls.count("Director-Agent") == 3


def test_run_researches_gaps_in_another_loop(monkeypatch):
    calls = fake_pipeline(
        monkeypatch,
        [
            'R1\n```json\n{"needs_more_research": true, "gaps": ["g"]}\n```',
            'R2\n```json\n{"needs_more_research": true, "gaps": ["h"]}\n```',
        ],
    )
    AdvancedResearch(max_loops=2).run("query")
    assert calls.count("Director-Agent") == 5


def test_output_types(monkeypatch):
    fake_pipeline(monkeypatch, ["Report [1]", "Report [1]"])
    history = AdvancedResearch(output_type="list").run("query")
    assert [message["role"] for message in history] == [
        "human",
        "Director-Agent",
        "Worker-Search-Agent-1",
        "Worker-Search-Agent-2",
        "Citation-Agent",
    ]
    assert isinstance(
        AdvancedResearch(output_type="json").run("query"), str
    )
    with pytest.raises(ValueError):
        AdvancedResearch(output_type="yaml")


def test_run_requires_a_task():
    with pytest.raises(ValueError):
        AdvancedResearch().run()


def test_run_outputs_match_the_schemas(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    fake_pipeline(monkeypatch, ["Report [1]", "Report [1]"])
    research = AdvancedResearch(export_on=True)
    research.run("query")

    export_file = next((tmp_path / "examples" / "outputs").iterdir())
    ResearchExport.model_validate_json(export_file.read_text())
    UsageSummary.model_validate(research.get_usage())
    for result in research.worker_results:
        SubagentResult.model_validate(result)
    StepResult.model_validate(research.step("query"))
    assert set(AdvancedResearchConfig.model_fields) == set(
        inspect.signature(AdvancedResearch).parameters
    )


@pytest.mark.parametrize(
    "replies, error",
    [
        (["", '{"findings": "fact [1]"}'], None),
        (["", ""], "returned no findings from its sources"),
    ],
)
def test_subagent_retries_once_when_it_returns_no_findings(
    monkeypatch, replies, error
):
    monkeypatch.setattr(
        m, "exa_search", lambda q, n, c: [make_result("https://a")]
    )
    replies, calls = iter(replies), []
    monkeypatch.setattr(
        m,
        "swarms_agent",
        lambda **k: calls.append(k) or (next(replies), 0.1),
    )
    result = run_agent(1, "question", SourceRegistry())
    assert len(calls) == 2
    assert result.get("error") == error


def test_auto_variant_lets_the_lead_choose_the_settings(monkeypatch):
    monkeypatch.setattr(
        m, "exa_search", lambda q, n, c: [make_result(f"https://{q}")]
    )
    plans, workers = [], []

    def fake_agent(agent_name, system_prompt, task, **kwargs):
        if "Lead Researcher in a multi-agent" in system_prompt:
            plans.append({"system_prompt": system_prompt, **kwargs})
            plan = (
                '{"complexity": "simple", "subtasks": [{"objective": "o"}],'
                ' "settings": {"max_loops": 2, "worker_search_rounds": 99,'
                ' "exa_search_num_results": "many"}}'
            )
            return plan, 0.1
        if "Research Subagent" in system_prompt:
            workers.append(kwargs)
            return '{"findings": "fact [1]"}', 0.1
        return "Report [1]", 0.1

    monkeypatch.setattr(m, "swarms_agent", fake_agent)
    research = AdvancedResearch(
        variant="auto",
        director_max_tokens=9000,
        director_reasoning_effort="low",
        worker_reasoning_effort="high",
    )
    research.run("query")

    assert "Choose the research settings" in plans[0]["system_prompt"]
    # The planning call is no longer capped at 2,000 tokens.
    assert plans[0]["max_tokens"] == 9000
    assert plans[0]["reasoning_effort"] == "low"
    assert workers[0]["reasoning_effort"] == "high"
    assert research.max_loops == 2
    # Above the limit is capped; an unreadable value keeps the default.
    assert research.config.worker_search_rounds == 3
    assert research.config.exa_search_num_results == 5
    with pytest.raises(ValueError):
        AdvancedResearch(variant="bogus")


def test_run_streams_the_lead_and_reports_each_subagent(monkeypatch):
    monkeypatch.setattr(
        m, "exa_search", lambda q, n, c: [make_result(f"https://{q}")]
    )

    def fake_agent(
        agent_name,
        system_prompt,
        task,
        streaming_callback=None,
        **kwargs,
    ):
        if "Research Subagent" in system_prompt:
            assert streaming_callback is None
            return '{"findings": "fact [1]"}', 0.1
        for token in ("a", "b"):
            streaming_callback(token)
        if "Lead Researcher in a multi-agent" in system_prompt:
            return (
                '{"complexity": "simple", "subtasks": [{"objective": "o"}]}',
                0.1,
            )
        return "Report [1]", 0.1

    monkeypatch.setattr(m, "swarms_agent", fake_agent)
    events = []
    report = AdvancedResearch().run(
        "query", streaming_callback=events.append
    )

    assert [(e["stage"], e["token"]) for e in events[:-1]] == [
        ("plan", "a"),
        ("plan", "b"),
        ("search", "\nRunning 1 search subagents\n"),
        ("search", "Worker-Search-Agent-1 finished with 1 sources\n"),
        ("report", "a"),
        ("report", "b"),
        ("citations", "a"),
        ("citations", "b"),
    ]
    assert events[-1]["stage"] == "references"
    assert report.endswith(events[-1]["token"])


@pytest.mark.parametrize(
    "prompt",
    [
        get_orchestrator_prompt(),
        get_orchestrator_prompt(max_subagents=1),
        get_orchestrator_prompt(max_subagents=10, auto=True),
        get_subagent_prompt(),
        get_synthesis_prompt(),
        get_citation_prompt(),
    ],
)
def test_prompts_have_no_titles_in_all_caps(prompt):
    for line in prompt.splitlines():
        title = line.split(":")[0].strip("#*- ")
        assert not title.isupper(), line
