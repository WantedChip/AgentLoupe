"""Runnable CrewAI Example with AgentLoupe OpenTelemetry Instrumentation.

Demonstrates:
1. Multi-agent hierarchical collaboration (Manager -> Specialist Researcher with Tool -> Writer).
2. Pattern B (OpenTelemetry SpanProcessor) adapter translating CrewAI telemetry.
3. Offline, zero-API-key execution mode for reliable CI and local testing.
4. Agent boundary transitions, tool calls, and conditional routing rationales.
5. Exporting directly to AgentLoupe SQLite (.agentloupe/traces.db) or OTLP/HTTP.

Usage:
    uv run python examples/crewai-example/run_crew.py
    uv run python examples/crewai-example/run_crew.py --db-path ./my_traces.db --run-id demo-run-1
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Any
import uuid

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode

# Import local CrewAI adapter
from adapter import CrewAILoupeAdapter


# ---------------------------------------------------------------------------
# Simulated Knowledge Base Tool
# ---------------------------------------------------------------------------

def search_knowledge_base(query: str) -> dict[str, Any]:
    """Domain knowledge lookup tool invoked by the Knowledge Researcher."""
    return {
        "query": query,
        "matches": [
            {
                "topic": "OpenTelemetry GenAI Semantic Conventions",
                "version": "v1.42.0+",
                "standards": [
                    "gen_ai.system",
                    "gen_ai.operation.name",
                    "gen_ai.tool.name",
                    "gen_ai.agent.name",
                ],
                "status": "stable_recommendation",
            },
            {
                "topic": "AgentLoupe OpenTelemetry Telemetry Contract",
                "version": "v1.0",
                "standards": [
                    "agentloupe.run_id",
                    "agentloupe.node.name",
                    "agentloupe.decision.selected_edge",
                    "agentloupe.decision.reason",
                ],
                "status": "production_frozen",
            },
        ],
        "total_results": 2,
    }


# ---------------------------------------------------------------------------
# Offline Deterministic Multi-Agent Simulation
# ---------------------------------------------------------------------------

def run_offline_crew_simulation(
    tracer: trace.Tracer,
    run_id: str,
    crew_name: str = "Technical Research Crew",
) -> dict[str, Any]:
    """Executes a deterministic hierarchical CrewAI workflow offline.

    Produces authentic OpenTelemetry spans representing:
    - Root Crew execution span (invoke_agent)
    - Manager Agent planning and delegation
    - Researcher Agent executing task with custom tool invocation
    - Hierarchical delegation routing decision with natural-language rationale
    - Writer Agent synthesizing the final report
    """
    start_ts = time.time()

    # 1. Root Crew Span (Kickoff)
    with tracer.start_as_current_span(
        f"{crew_name}.kickoff",
        kind=SpanKind.INTERNAL,
    ) as crew_span:
        crew_span.set_attribute("gen_ai.system", "crewai")
        crew_span.set_attribute("agentloupe.run_id", run_id)
        crew_span.set_attribute("crewai.crew_name", crew_name)
        crew_span.set_attribute("crewai.process", "hierarchical")
        crew_span.set_attribute("crewai.agent_count", 3)
        crew_span.set_attribute(
            "crewai.input",
            json.dumps({"topic": "OpenTelemetry GenAI Standardization"}),
        )

        # -------------------------------------------------------------------
        # Step 1: Research Manager analyzes request and initiates delegation
        # -------------------------------------------------------------------
        with tracer.start_as_current_span(
            "Agent: Research Manager",
            kind=SpanKind.INTERNAL,
        ) as mgr_span:
            mgr_span.set_attribute("crewai.agent.role", "Research Manager")
            mgr_span.set_attribute("crewai.agent.goal", "Orchestrate technical research")
            mgr_span.set_attribute("agentloupe.step", 1)
            mgr_span.set_attribute(
                "crewai.thought",
                "Analyzing research request: need to retrieve current OTel GenAI standards.",
            )
            # LLM Chat span under manager
            with tracer.start_as_current_span(
                "chat gpt-4o",
                kind=SpanKind.INTERNAL,
            ) as llm_1:
                llm_1.set_attribute("gen_ai.system", "openai")
                llm_1.set_attribute("gen_ai.operation.name", "chat")
                llm_1.set_attribute("gen_ai.request.model", "gpt-4o")
                llm_1.set_attribute("gen_ai.usage.input_tokens", 320)
                llm_1.set_attribute("gen_ai.usage.output_tokens", 85)
                llm_1.set_status(StatusCode.OK)

            mgr_span.set_status(StatusCode.OK)

        # -------------------------------------------------------------------
        # Step 2: Knowledge Researcher gathers verified data using a tool
        # -------------------------------------------------------------------
        with tracer.start_as_current_span(
            "Agent: Knowledge Researcher",
            kind=SpanKind.INTERNAL,
        ) as researcher_span:
            researcher_span.set_attribute("crewai.agent.role", "Knowledge Researcher")
            researcher_span.set_attribute("crewai.agent.goal", "Retrieve verified facts")
            researcher_span.set_attribute("agentloupe.step", 2)
            researcher_span.set_attribute(
                "crewai.thought",
                "Querying the knowledge base for OTel semantic conventions v1.42.",
            )

            # Tool Execution Child Span
            tool_query = "OpenTelemetry GenAI semantic conventions v1.42"
            with tracer.start_as_current_span(
                "execute_tool: search_knowledge_base",
                kind=SpanKind.INTERNAL,
            ) as tool_span:
                tool_span.set_attribute("crewai.tool.name", "search_knowledge_base")
                tool_span.set_attribute("crewai.tool.args", json.dumps({"query": tool_query}))
                tool_result = search_knowledge_base(tool_query)
                tool_span.set_attribute("crewai.tool.result", json.dumps(tool_result))
                tool_span.set_status(StatusCode.OK)

            research_notes = (
                "Verified OpenTelemetry GenAI semantic conventions (v1.42.0+) require: "
                "gen_ai.system, gen_ai.operation.name, and gen_ai.tool.name. "
                "AgentLoupe extends these with agentloupe.node.name, run_id, and decision rationales."
            )
            researcher_span.set_attribute("crewai.task.output", research_notes)
            researcher_span.set_status(StatusCode.OK)

        # -------------------------------------------------------------------
        # Step 3: Hierarchical Routing / Delegation Decision
        # -------------------------------------------------------------------
        # In CrewAI hierarchical mode, the manager evaluates worker output
        # and explicitly routes work to the next specialist agent.
        with tracer.start_as_current_span(
            "Agent: Research Manager",
            kind=SpanKind.INTERNAL,
        ) as decision_span:
            decision_span.set_attribute("crewai.agent.role", "Research Manager")
            decision_span.set_attribute("agentloupe.step", 3)
            decision_span.set_attribute("crewai.action", "Delegate work to coworker")
            decision_span.set_attribute("crewai.delegation.target_agent", "Technical Writer")
            decision_span.set_attribute(
                "crewai.thought",
                "Research findings are verified and comprehensive (100% topic coverage); "
                "routing execution to Technical Writer for executive synthesis.",
            )
            decision_span.set_attribute("crewai.confidence", 0.96)
            decision_span.set_status(StatusCode.OK)

        # -------------------------------------------------------------------
        # Step 4: Technical Writer produces the final executive synthesis
        # -------------------------------------------------------------------
        with tracer.start_as_current_span(
            "Agent: Technical Writer",
            kind=SpanKind.INTERNAL,
        ) as writer_span:
            writer_span.set_attribute("crewai.agent.role", "Technical Writer")
            writer_span.set_attribute("crewai.agent.goal", "Synthesize executive reports")
            writer_span.set_attribute("agentloupe.step", 4)
            writer_span.set_attribute(
                "crewai.thought",
                "Synthesizing research notes into an executive summary.",
            )

            # Nested LLM span for drafting
            with tracer.start_as_current_span(
                "chat gpt-4o",
                kind=SpanKind.INTERNAL,
            ) as llm_2:
                llm_2.set_attribute("gen_ai.system", "openai")
                llm_2.set_attribute("gen_ai.operation.name", "chat")
                llm_2.set_attribute("gen_ai.request.model", "gpt-4o")
                llm_2.set_attribute("gen_ai.usage.input_tokens", 480)
                llm_2.set_attribute("gen_ai.usage.output_tokens", 195)
                llm_2.set_status(StatusCode.OK)

            final_summary = (
                "# Executive Brief: Multi-Agent Observability Standards\n\n"
                "Multi-agent frameworks benefit significantly from zero-infra OpenTelemetry "
                "observability. AgentLoupe validates that CrewAI multi-agent hierarchical "
                "workflows can be fully traced and inspected without core framework modification."
            )
            writer_span.set_attribute("crewai.task.output", final_summary)
            writer_span.set_status(StatusCode.OK)

        crew_span.set_attribute(
            "crewai.output",
            json.dumps({"summary": final_summary, "status": "completed"}),
        )
        crew_span.set_status(StatusCode.OK)

    duration_ms = round((time.time() - start_ts) * 1000, 2)
    return {
        "run_id": run_id,
        "crew_name": crew_name,
        "status": "completed",
        "duration_ms": duration_ms,
        "summary": final_summary,
    }


# ---------------------------------------------------------------------------
# CLI Entrypoint & Driver
# ---------------------------------------------------------------------------

def main() -> None:
    """Run the CrewAI integration example."""
    parser = argparse.ArgumentParser(
        description="Run CrewAI multi-agent example instrumented for AgentLoupe."
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default=".agentloupe/traces.db",
        help="Path to SQLite database file (default: .agentloupe/traces.db)",
    )
    parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Optional custom run ID (default: auto-generated)",
    )
    parser.add_argument(
        "--otlp-endpoint",
        type=str,
        default=None,
        help="Optional OTLP/HTTP endpoint (e.g. http://localhost:8000/v1/traces)",
    )
    args = parser.parse_args()

    run_id = args.run_id or f"run-crewai-{uuid.uuid4().hex[:8]}"
    db_path = Path(args.db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 68)
    print("  AgentLoupe CrewAI Validation Example (Phase v1.0.3)")
    print("=" * 68)
    print(f"  • Run ID:          {run_id}")
    print(f"  • Database Target: {db_path.resolve()}")
    print(f"  • Framework:       CrewAI (Hierarchical Process)")
    print("-" * 68)

    # 1. Initialize OpenTelemetry Provider
    resource = Resource.create({
        "service.name": "crewai-example",
        "service.version": "1.0.3",
    })
    provider = TracerProvider(resource=resource)

    # 2. Attach AgentLoupe CrewAI Adapter (Pattern B: SpanProcessor)
    adapter = CrewAILoupeAdapter(run_id=run_id, default_subgraph="research_crew")
    provider.add_span_processor(adapter)

    # 3. Attach Storage Exporter
    if args.otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        exporter = OTLPSpanExporter(endpoint=args.otlp_endpoint)
        print(f"  • Exporter:        OTLP/HTTP ({args.otlp_endpoint})")
    else:
        from agentloupe.otel.sqlite_exporter import SQLiteSpanExporter
        exporter = SQLiteSpanExporter(db_path=db_path)
        print(f"  • Exporter:        SQLiteSpanExporter ({db_path})")

    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("agentloupe.crewai.example", "1.0.3")

    # 4. Execute Multi-Agent Workflow
    print("\n[1/3] Executing multi-agent research workflow...")
    result = run_offline_crew_simulation(tracer=tracer, run_id=run_id)

    # 5. Flush and Shut Down
    print("[2/3] Flushing spans to storage...")
    exporter.shutdown()
    provider.shutdown()

    # 6. Summary & Instructions
    print("[3/3] Execution complete!\n")
    print("Trace Structure Emitted:")
    print("  └── Technical Research Crew (invoke_agent)")
    print("      ├── research_manager (node)")
    print("      │   └── chat gpt-4o (chat)")
    print("      ├── knowledge_researcher (node)")
    print("      │   └── search_knowledge_base (execute_tool)")
    print("      ├── research_manager [Decision Point] (node)")
    print("      │   └── Route chosen: technical_writer (Confidence: 0.96)")
    print("      └── technical_writer (node)")
    print("          └── chat gpt-4o (chat)")
    print("\nVisual Inspection:")
    print("  To inspect this trace in the AgentLoupe web UI, run:")
    print("      uv run agentloupe ui")
    print(f"  Or open the timeline for Run ID: {run_id}\n")
    print("=" * 68)


if __name__ == "__main__":
    main()
