"""Cost and usage tracking for a research run.

Token counts come from each swarms Agent call and are priced from the
model backend's price list. Exa searches are priced from Exa's published
rates. UsageTracker collects both for one run.
"""

import threading
from typing import Any

from swarms.utils import llm_backend

from advanced_research.schemas import DEFAULT_EXA_SEARCH_TYPE

# Exa /search pricing (USD per 1k requests). Base covers up to 10 results;
# contents for those results are included. See https://exa.ai/docs/admin/pricing
EXA_SEARCH_BASE_PER_1K = {
    "lite": 4.0,
    "instant": 4.0,
    "auto": 7.0,
    "fast": 7.0,
    "deep": 12.0,
    "deep-lite": 12.0,
    "deep-reasoning": 15.0,
}
EXA_EXTRA_RESULT_PER_1K = 1.0


def _empty_token_usage() -> dict[str, Any]:
    """Return a zeroed token and cost total."""
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "total_cost": 0.0,
        "calls": 0,
    }


def estimate_model_cost(
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
) -> float:
    """Estimate one model call's cost in USD from the model price list.

    Reads prices from the model backend swarms calls through. Cached input
    tokens are priced at the cache-read rate when the model has one. A
    model missing from the price list costs 0.0, so a run never fails over
    pricing.

    Args:
        model_name: The model the call used.
        input_tokens: Input tokens, cached ones included.
        output_tokens: Output tokens.
        cached_tokens: The part of input_tokens read from the prompt cache.

    Returns:
        The estimated cost in USD.
    """
    try:
        info = llm_backend.get_model_info(model_name)
    # litellm raises a bare Exception for a model it has no price for.
    except Exception:  # noqa: BLE001
        return 0.0
    input_rate = float(info.get("input_cost_per_token") or 0.0)
    output_rate = float(info.get("output_cost_per_token") or 0.0)
    cached_rate = info.get("cache_read_input_token_cost")
    cached_rate = (
        input_rate if cached_rate is None else float(cached_rate)
    )
    cached_tokens = min(cached_tokens, input_tokens)
    return (
        (input_tokens - cached_tokens) * input_rate
        + cached_tokens * cached_rate
        + output_tokens * output_rate
    )


def agent_call_usage(
    model_name: str, token_usage: dict[str, Any]
) -> dict[str, Any]:
    """Turn an Agent's token counts into a usage dict with its cost."""
    input_tokens = int(token_usage.get("input_tokens") or 0)
    output_tokens = int(token_usage.get("output_tokens") or 0)
    total_tokens = int(
        token_usage.get("total_tokens")
        or (input_tokens + output_tokens)
    )
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "total_cost": estimate_model_cost(
            model_name,
            input_tokens,
            output_tokens,
            int(token_usage.get("cached_tokens") or 0),
        ),
        "calls": 1,
    }


def coerce_usage(usage_or_cost: Any) -> dict[str, Any]:
    """Accept a full usage dict or a bare cost float (for simple fakes)."""
    if isinstance(usage_or_cost, dict):
        input_tokens = int(usage_or_cost.get("input_tokens") or 0)
        output_tokens = int(usage_or_cost.get("output_tokens") or 0)
        total_tokens = int(
            usage_or_cost.get("total_tokens")
            or (input_tokens + output_tokens)
        )
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "total_cost": float(
                usage_or_cost.get("total_cost") or 0.0
            ),
            "calls": int(usage_or_cost.get("calls") or 1),
        }
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "total_cost": float(usage_or_cost or 0.0),
        "calls": 1,
    }


def _add_usage(
    total: dict[str, Any], usage: dict[str, Any]
) -> dict[str, Any]:
    """Add one usage dict's tokens, cost and calls into a running total."""
    total["input_tokens"] += usage.get("input_tokens", 0)
    total["output_tokens"] += usage.get("output_tokens", 0)
    total["total_tokens"] += usage.get("total_tokens", 0)
    total["total_cost"] += float(usage.get("total_cost") or 0.0)
    total["calls"] += int(usage.get("calls") or 0)
    return total


def estimate_exa_search_cost(
    num_results: int,
    search_type: str = DEFAULT_EXA_SEARCH_TYPE,
) -> float:
    """Estimate Exa /search cost in USD for one request.

    The base price covers up to 10 results; each result above 10 adds
    EXA_EXTRA_RESULT_PER_1K per 1k requests.

    Args:
        num_results: Results requested.
        search_type: Exa search type.

    Returns:
        The estimated cost in USD.
    """
    base = EXA_SEARCH_BASE_PER_1K.get(
        search_type, EXA_SEARCH_BASE_PER_1K[DEFAULT_EXA_SEARCH_TYPE]
    )
    extras = max(0, int(num_results) - 10)
    return (base + extras * EXA_EXTRA_RESULT_PER_1K) / 1000.0


class UsageTracker:
    """Thread-safe token and cost tracker for one research run."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.calls: list[dict[str, Any]] = []
        self.swarms = _empty_token_usage()
        self.exa = {
            "searches": 0,
            "results": 0,
            "total_cost": 0.0,
        }

    def record_swarms(
        self,
        agent_name: str,
        usage: dict[str, Any],
        *,
        model_name: str | None = None,
        stage: str | None = None,
    ) -> None:
        """Record one agent call.

        Args:
            agent_name: The agent that made the call.
            usage: The call's usage dict, or a bare cost.
            model_name: The model the call used.
            stage: plan, report, citations or search round n.
        """
        parsed = coerce_usage(usage)
        entry = {
            "service": "swarms",
            "agent_name": agent_name,
            "model_name": model_name,
            "stage": stage,
            **parsed,
        }
        with self._lock:
            self.calls.append(entry)
            _add_usage(self.swarms, parsed)

    def record_exa(
        self,
        query: str,
        *,
        search_type: str,
        num_results_requested: int,
        num_results_returned: int,
        cost: float,
    ) -> None:
        """Record one Exa search.

        Args:
            query: The search query.
            search_type: Exa search type.
            num_results_requested: Results asked for.
            num_results_returned: Results Exa returned.
            cost: Estimated cost in USD.
        """
        entry = {
            "service": "exa",
            "query": query,
            "search_type": search_type,
            "num_results_requested": num_results_requested,
            "num_results_returned": num_results_returned,
            "total_cost": float(cost),
        }
        with self._lock:
            self.calls.append(entry)
            self.exa["searches"] += 1
            self.exa["results"] += int(num_results_returned)
            self.exa["total_cost"] += float(cost)

    def merge_worker(self, usage: dict[str, Any] | None) -> None:
        """Fold a subagent's nested usage (swarms + exa) into this tracker."""
        if not usage:
            return
        for call in usage.get("calls") or []:
            service = call.get("service")
            if service == "swarms":
                self.record_swarms(
                    call.get("agent_name") or "worker",
                    call,
                    model_name=call.get("model_name"),
                    stage=call.get("stage"),
                )
            elif service == "exa":
                self.record_exa(
                    call.get("query") or "",
                    search_type=call.get("search_type")
                    or DEFAULT_EXA_SEARCH_TYPE,
                    num_results_requested=int(
                        call.get("num_results_requested") or 0
                    ),
                    num_results_returned=int(
                        call.get("num_results_returned") or 0
                    ),
                    cost=float(call.get("total_cost") or 0.0),
                )

    def summary(self) -> dict[str, Any]:
        """Return the run's totals and every recorded call."""
        with self._lock:
            swarms_cost = float(self.swarms["total_cost"])
            exa_cost = float(self.exa["total_cost"])
            return {
                "input_tokens": self.swarms["input_tokens"],
                "output_tokens": self.swarms["output_tokens"],
                "total_tokens": self.swarms["total_tokens"],
                "swarms_calls": self.swarms["calls"],
                "swarms_cost_usd": round(swarms_cost, 6),
                "exa_searches": self.exa["searches"],
                "exa_results": self.exa["results"],
                "exa_cost_usd": round(exa_cost, 6),
                "total_cost_usd": round(swarms_cost + exa_cost, 6),
                "calls": list(self.calls),
            }
