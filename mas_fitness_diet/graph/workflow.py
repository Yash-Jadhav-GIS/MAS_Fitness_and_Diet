"""LangGraph workflow assembly (HLD Part II, section 31)."""

from __future__ import annotations

from functools import partial
from time import perf_counter
from typing import Any, Callable

from langgraph.graph import END, START, StateGraph

from graph import nodes
from graph.edges import route_after_safety, route_after_validation
from graph.state import FitnessDietState
from services.llm_service import LLMService
from utils.logging_config import get_logger

logger = get_logger("workflow")


def _logged_step(
    name: str, node: Callable[..., dict[str, Any]]
) -> Callable[..., dict[str, Any]]:
    """Log graph step boundaries without logging user data or node outputs."""

    def run(state: dict[str, Any], *args, **kwargs):
        request_id = state.get("request_id", "unknown")
        started = perf_counter()
        logger.info("STEP START request_id=%s step=%s", request_id, name)
        try:
            result = node(state, *args, **kwargs)
        except Exception as exc:
            logger.error(
                "STEP ERROR request_id=%s step=%s exception=%s",
                request_id,
                name,
                type(exc).__name__,
            )
            raise
        duration_ms = round((perf_counter() - started) * 1000)
        logger.info(
            "STEP COMPLETE request_id=%s step=%s duration_ms=%s",
            request_id,
            name,
            duration_ms,
        )
        return result

    return run


def build_workflow(llm_service: LLMService | None = None):
    """Compile a fresh workflow; an LLM service can be injected for tests."""

    llm = llm_service or LLMService()
    builder = StateGraph(FitnessDietState)

    builder.add_node(
        "calculations", _logged_step("calculations", nodes.calculations_node)
    )
    builder.add_node(
        "profile_analysis",
        _logged_step(
            "profile_analysis",
            partial(nodes.profile_analysis_node, llm_service=llm),
        ),
    )
    builder.add_node(
        "safety_assessment",
        _logged_step("safety_assessment", nodes.safety_assessment_node),
    )
    builder.add_node(
        "nutrition_agent",
        _logged_step("nutrition_agent", partial(nodes.nutrition_node, llm_service=llm)),
    )
    builder.add_node(
        "fitness_agent",
        _logged_step("fitness_agent", partial(nodes.fitness_node, llm_service=llm)),
    )
    builder.add_node("aggregator", _logged_step("aggregator", nodes.aggregator_node))
    builder.add_node(
        "validation",
        _logged_step("validation", partial(nodes.validation_node, llm_service=llm)),
    )
    builder.add_node(
        "correction",
        _logged_step("correction", partial(nodes.correction_node, llm_service=llm)),
    )
    builder.add_node(
        "pdf_generator", _logged_step("pdf_generator", nodes.pdf_generator_node)
    )
    builder.add_node(
        "safety_stop", _logged_step("safety_stop", nodes.safety_stop_node)
    )
    builder.add_node(
        "validation_failed",
        _logged_step("validation_failed", nodes.validation_failed_node),
    )

    builder.add_edge(START, "calculations")
    builder.add_edge("calculations", "profile_analysis")
    builder.add_edge("profile_analysis", "safety_assessment")
    builder.add_conditional_edges(
        "safety_assessment",
        route_after_safety,
        {
            "nutrition_agent": "nutrition_agent",
            "fitness_agent": "fitness_agent",
            "safety_stop": "safety_stop",
        },
    )
    # Each branch leads to the aggregator. A list of predecessors would act as
    # a barrier and deadlock when safety permits only one branch.
    builder.add_edge("nutrition_agent", "aggregator")
    builder.add_edge("fitness_agent", "aggregator")
    builder.add_edge("aggregator", "validation")
    builder.add_conditional_edges(
        "validation",
        route_after_validation,
        {
            "correction": "correction",
            "pdf_generator": "pdf_generator",
            "validation_failed": "validation_failed",
        },
    )
    builder.add_edge("correction", "validation")

    builder.add_edge("pdf_generator", END)
    builder.add_edge("safety_stop", END)
    builder.add_edge("validation_failed", END)

    return builder.compile()


def run_workflow(
    initial_state: dict[str, Any],
    llm_service: LLMService | None = None,
    on_step=None,
):
    """Run the graph, optionally reporting each executed node for progress UI.

    Without ``on_step`` this is a plain ``invoke`` (used by tests). With a
    callback the graph is streamed and partial updates are accumulated into the
    same final-state shape.
    """

    graph = build_workflow(llm_service)
    if on_step is None:
        return graph.invoke(initial_state)

    result: dict[str, Any] = dict(initial_state)
    for step in graph.stream(initial_state, stream_mode="updates"):
        for node_name, update in step.items():
            result.update(update)
            if on_step:
                on_step(node_name)
    return result
