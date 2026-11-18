# Getting Started: Zero to First Trace

Welcome to AgentLoupe! This step-by-step tutorial will guide you from a blank terminal to viewing your first live multi-agent execution trace across three major agent frameworks: **LangGraph**, **PydanticAI**, and **CrewAI**.

---

## 1. Prerequisites

Before starting, ensure you have:
- **Python 3.10+** installed on your system (`python --version`).
- A modern package manager such as [`uv`](https://docs.astral.sh/uv/) (recommended) or standard `pip`.
- A modern web browser (Chrome, Edge, Safari, Firefox).

---

## 2. Installation

Install `agentloupe` in your virtual environment:

=== "uv (Recommended)"
    ```bash
    uv add agentloupe
    ```

=== "pip"
    ```bash
    pip install agentloupe
    ```

Verify the installation:
```bash
agentloupe --version
# Output: AgentLoupe version 0.1.0
```

---

## 3. Tutorial 1: LangGraph

[LangGraph](https://langchain-ai.github.io/langgraph/) builds stateful, multi-agent workflows using a graph abstraction with cyclical loops and conditional edges.

### 3.1 Complete Code Example

Create a file named `langgraph_demo.py`:

```python
from typing import Annotated, TypedDict
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langgraph.graph import StateGraph, END
from agentloupe.integrations.langgraph import instrument

# 1. Define graph state
class AgentState(TypedDict):
    messages: list[BaseMessage]
    next_step: str

# 2. Define node handlers
def supervisor_node(state: AgentState) -> dict:
    """Analyze the user request and decide whether to research or finalize."""
    last_msg = state["messages"][-1].content
    if "data" in last_msg.lower():
        return {
            "next_step": "researcher",
            "messages": [AIMessage(content="Routing to researcher: user requested data analysis.")],
        }
    return {
        "next_step": "finalizer",
        "messages": [AIMessage(content="Routing directly to finalizer: general query.")],
    }

def researcher_node(state: AgentState) -> dict:
    """Perform simulated data research."""
    return {
        "next_step": "finalizer",
        "messages": [AIMessage(content="Researcher findings: Q3 growth is +14.2% YoY.")],
    }

def finalizer_node(state: AgentState) -> dict:
    """Compile the final answer."""
    return {
        "messages": [AIMessage(content="Final summary generated successfully.")],
    }

# 3. Build the StateGraph
workflow = StateGraph(AgentState)
workflow.add_node("supervisor", supervisor_node)
workflow.add_node("researcher", researcher_node)
workflow.add_node("finalizer", finalizer_node)

workflow.set_entry_point("supervisor")

# 4. Add conditional routing edges
workflow.add_conditional_edges(
    "supervisor",
    lambda state: state["next_step"],
    {"researcher": "researcher", "finalizer": "finalizer"},
)
workflow.add_edge("researcher", "finalizer")
workflow.add_edge("finalizer", END)

# 5. Compile and instrument with AgentLoupe
app = workflow.compile()
instrument(app)

# 6. Execute the workflow
if __name__ == "__main__":
    print("Running LangGraph agent pipeline...")
    result = app.invoke({
        "messages": [HumanMessage(content="Please provide the latest data figures.")],
        "next_step": "",
    })
    print("Execution complete. Output:", result["messages"][-1].content)
```

### 3.2 Running and Observing

Run the script:
```bash
python langgraph_demo.py
```

What happens under the hood:
1. AgentLoupe attaches its `AgentLoupeCallbackHandler` to your LangGraph app.
2. The local SQLite store initializes at `.agentloupe/traces.db`.
3. AgentLoupe's background server daemon starts on `http://127.0.0.1:8000`.
4. Open your browser to **`http://localhost:8000`**. You will see your run appear with nodes `supervisor -> researcher -> finalizer`, with the conditional routing choice and rationale captured automatically!

---

## 4. Tutorial 2: PydanticAI

[PydanticAI](https://ai.pydantic.dev/) is a type-safe agent framework centered on structured validation and dependency injection.

### 4.1 Complete Code Example

Create a file named `pydantic_demo.py`:

```python
import asyncio
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.test import TestModel
from agentloupe.integrations.pydantic_ai import instrument_pydantic_ai

# 1. Enable AgentLoupe instrumentation for PydanticAI
instrument_pydantic_ai()

# 2. Define an agent with a test model (zero cost, zero API keys)
agent = Agent(
    model=TestModel(custom_result_text="Weather in San Francisco is 68°F and sunny."),
    system_prompt="You are a helpful travel assistant.",
)

# 3. Add an agent tool
@agent.tool
def get_current_weather(ctx: RunContext[None], location: str) -> str:
    """Fetch the current weather for a specified location."""
    return f"68°F, clear skies in {location}"

# 4. Run the agent
async def main():
    print("Executing PydanticAI agent...")
    result = await agent.run("What's the weather in San Francisco?")
    print("Agent Output:", result.data)

if __name__ == "__main__":
    asyncio.run(main())
```

### 4.2 Running and Observing

Execute the script:
```bash
python pydantic_demo.py
```

In the AgentLoupe UI on `http://localhost:8000`:
- The root agent invocation span `pydantic_ai.agent` captures the prompt, system prompt, and parameters.
- The `execute_tool` child span shows `get_current_weather` with arguments `{"location": "San Francisco"}`.
- Model latency, token metrics, and tool execution status render in real time.

---

## 5. Tutorial 3: CrewAI

[CrewAI](https://crewai.com/) orchestrates autonomous role-playing agents in collaborative teams with hierarchical or sequential delegation.

### 5.1 Complete Code Example

Create a file named `crewai_demo.py`:

```python
import os
from examples.crewai_example.adapter import CrewAILoupeAdapter
from crewai import Agent, Crew, Process, Task
from crewai.tools import tool

# 1. Attach the AgentLoupe SpanProcessor adapter
CrewAILoupeAdapter.attach()

# 2. Define custom tools
@tool("KnowledgeBaseSearch")
def search_kb(query: str) -> str:
    """Search the internal documentation repository."""
    return "AgentLoupe provides zero-infra OpenTelemetry debugging for multi-agent workflows."

# 3. Define agents
researcher = Agent(
    role="Senior Research Analyst",
    goal="Uncover cutting-edge developer observability patterns",
    backstory="You are a seasoned software research engineer specialized in OpenTelemetry.",
    tools=[search_kb],
    verbose=True,
)

writer = Agent(
    role="Technical Content Strategist",
    goal="Synthesize complex technical research into clear guides",
    backstory="You are an expert technical writer explaining complex architecture simply.",
    verbose=True,
)

# 4. Define tasks
research_task = Task(
    description="Research the latest architecture for zero-infra agent debugging.",
    expected_output="A bulleted summary of key architectural advantages.",
    agent=researcher,
)

write_task = Task(
    description="Write a 1-paragraph overview based on the researcher's findings.",
    expected_output="A concise executive paragraph.",
    agent=writer,
)

# 5. Form the Crew
crew = Crew(
    agents=[researcher, writer],
    tasks=[research_task, write_task],
    process=Process.sequential,
    verbose=True,
)

if __name__ == "__main__":
    print("Kicking off CrewAI workflow...")
    # For a deterministic offline run with zero network/API keys,
    # see examples/crewai-example/run_crew.py --offline
    result = crew.kickoff()
    print("Crew output:", result)
```

### 5.2 Deterministic Offline Execution Mode

AgentLoupe ships with a complete offline simulation for CrewAI in `examples/crewai-example/`:
```bash
python examples/crewai-example/run_crew.py --offline
```
This executes a 3-agent hierarchical crew (Lead Manager -> Research Specialist -> Technical Writer) in **0.4 seconds** with **zero API keys**, **zero network calls**, and **zero cost**, generating complete spans, tool executions, and manager delegation thoughts!

---

## 6. Exploring the AgentLoupe UI

Once your agent runs, navigate to **`http://localhost:8000`** in your browser:

```
┌────────────────────────────────────────────────────────────────────────┐
│ AgentLoupe    Runs: [run_20261118_101]   Filter: [All Spans ▼]  ~est $0.002 │
├──────────────────────────────────┬─────────────────────────────────────┤
│ ┌──────────────────────────────┐ │ ┌─ State Inspector ───────────────┐ │
│ │  Timeline Waterfall View     │ │ │ Node: supervisor_node           │ │
│ │  ▼ supervisor_node  (120ms)  │ │ │ System: langgraph               │ │
│ │    ├─ gen_ai.call   (85ms)   │ │ │ Status: OK                      │ │
│ │    └─ eval_route    (35ms)   │ │ │                                 │ │
│ │  ▶ researcher_node  (450ms)  │ │ │ Attributes:                     │ │
│ │    └─ execute_tool  (110ms)  │ │ │   agentloupe.node.name: supervi │ │
│ │  ▶ finalizer_node   (90ms)   │ │ │   agentloupe.decision.reason:   │ │
│ └──────────────────────────────┘ │ │     "User requested data..."    │ │
│ ┌──────────────────────────────┐ │ │                                 │ │
│ │  React Flow DAG Execution    │ │ │ Input:                          │ │
│ │  [supervisor] ──► [researcher] │ │   {"messages": [...]}           │ │
│ │       │                 │    │ │ Output:                         │ │
│ │       └─────────► [finalizer]│ │   {"next_step": "researcher"}     │ │
│ └──────────────────────────────┘ │ └─────────────────────────────────┘ │
└──────────────────────────────────┴─────────────────────────────────────┘
```

### 6.1 Timeline Waterfall View
- **Hierarchical tree structure:** Spans render with nesting reflecting the exact parent-child execution relationship.
- **Time to First Token (TTFT):** Blue indicator marks the precise millisecond token #1 streamed back from the provider.
- **Status & Latency:** Spans glow green (`OK`) or red (`ERROR`), displaying exact microsecond durations.

### 6.2 DAG Graph View
- **Automatic Layout:** Uses `@xyflow/react` and `ELKjs` to compute a readable topological graph.
- **Loop Collapsing:** ReAct cycles through the same agent and tool are collapsed into a single card with an execution counter (e.g. `x14`) and pulsing status indicator, preventing infinite visual sprawl.

### 6.3 State Inspector
- Click any node or span in the graph or timeline to open the docked right-hand drawer.
- View structured input prompts, model completions, raw attributes, and tool return values with a one-click "Copy JSON" button.

### 6.4 Decision Rationales ("Why" Tab)
- Click on any conditional routing edge or node to view the extracted justification explaining *why* a particular branch was chosen.

### 6.5 Token & Cost Tracker
- Top navigation displays token usage breakdown (prompt tokens, completion tokens) and estimated USD costs based on static model pricing tables.

---

## 7. Managing the Server & Data Persistence

### Database Location
All trace spans, decision rationales, checkpoints, and anomaly metrics are written to:
```
.agentloupe/traces.db
```
To reset your environment and clear history at any time:
```bash
rm -rf .agentloupe/
```
Or customize the database location with an environment variable:
```bash
export AGENTLOUPE_DB_PATH="/path/to/custom_traces.db"
```

### Lazy Server Lifetime
- When you run an instrumented pipeline, AgentLoupe starts the server in the background automatically if it is not already running.
- **Zero Resource Waste:** The server automatically shuts down after **30 minutes of inactivity** (zero spans received and zero open WebSocket connections).
- To launch the server manually in foreground mode:
  ```bash
  agentloupe server --host 127.0.0.1 --port 8000
  ```

---

## Next Steps

Now that you have your first trace running, explore:
- **[Core Concepts](concepts.md):** Deep dive into OpenTelemetry spans, DAG derivation, decision rationale capture, and offline replay.
- **[CLI Reference](cli-reference.md):** Learn how to run CI regressions and export baselines from the command line.
- **[API Reference](api-reference.md):** Explore Python helper functions, REST endpoints, and WebSocket streaming protocols.
- **[CI Baselines Guide](ci-baselines.md):** Integrate automated agent behavior assertions into your GitHub Actions workflow.
