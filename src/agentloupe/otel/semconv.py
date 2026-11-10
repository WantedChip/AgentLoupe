"""OpenTelemetry GenAI Semantic Conventions pinning.

Mirrors OTel GenAI Semantic Conventions v1.42.0+ / v0.1.0 standalone package
to insulate against upstream experimental breaking renames.
"""

from enum import Enum


# Standard OTel GenAI Attribute Keys
GEN_AI_SYSTEM = "gen_ai.system"
GEN_AI_OPERATION_NAME = "gen_ai.operation.name"
GEN_AI_REQUEST_MODEL = "gen_ai.request.model"
GEN_AI_REQUEST_TEMPERATURE = "gen_ai.request.temperature"
GEN_AI_REQUEST_TOP_P = "gen_ai.request.top_p"
GEN_AI_REQUEST_MAX_TOKENS = "gen_ai.request.max_tokens"
GEN_AI_REQUEST_PRESENCE_PENALTY = "gen_ai.request.presence_penalty"
GEN_AI_REQUEST_FREQUENCY_PENALTY = "gen_ai.request.frequency_penalty"
GEN_AI_REQUEST_STOP_SEQUENCES = "gen_ai.request.stop_sequences"

GEN_AI_RESPONSE_ID = "gen_ai.response.id"
GEN_AI_RESPONSE_MODEL = "gen_ai.response.model"
GEN_AI_RESPONSE_FINISH_REASONS = "gen_ai.response.finish_reasons"

GEN_AI_USAGE_INPUT_TOKENS = "gen_ai.usage.input_tokens"
GEN_AI_USAGE_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
GEN_AI_USAGE_TOTAL_TOKENS = "gen_ai.usage.total_tokens"

# Span Event Names
GEN_AI_CONTENT_PROMPT = "gen_ai.content.prompt"
GEN_AI_CONTENT_COMPLETION = "gen_ai.content.completion"
GEN_AI_CONTENT_FIRST_CHUNK = "gen_ai.content.first_chunk"
GEN_AI_CONTENT_CHUNK = "gen_ai.content.chunk"
GEN_AI_CONTENT_CHUNK_PROGRESS = "gen_ai.content.chunk_progress"
GEN_AI_CONTENT_BATCH = "gen_ai.content.batch"

# Response & Timing Keys
GEN_AI_RESPONSE_TIME_TO_FIRST_TOKEN_MS = "gen_ai.response.time_to_first_token_ms"
AGENTLOUPE_TTFT_MS = "agentloupe.ttft_ms"

# AgentLoupe Internal / Extended Semantic Keys
AGENTLOUPE_RUN_ID = "agentloupe.run_id"
AGENTLOUPE_NODE_NAME = "agentloupe.node.name"
AGENTLOUPE_SUBGRAPH = "agentloupe.subgraph"
AGENTLOUPE_SESSION_ID = "agentloupe.session_id"
AGENTLOUPE_SESSION_ID_ALT = "agentloupe.session.id"
AGENTLOUPE_SESSION_LABEL = "agentloupe.session.label"

# Decision Rationale Semantic Keys (Phase v0.4)
AGENTLOUPE_DECISION_REASON = "agentloupe.decision.reason"
AGENTLOUPE_DECISION_SELECTED_EDGE = "agentloupe.decision.selected_edge"
AGENTLOUPE_DECISION_CONFIDENCE = "agentloupe.decision.confidence"

# MCP Semantic Conventions (Phase v0.5)
GEN_AI_TOOL_NAME = "gen_ai.tool.name"
AGENTLOUPE_MCP_TOOL_NAME = "agentloupe.mcp.tool_name"
AGENTLOUPE_MCP_SERVER = "agentloupe.mcp.server"
AGENTLOUPE_MCP_ARGUMENTS = "agentloupe.mcp.arguments"
AGENTLOUPE_MCP_RESULT = "agentloupe.mcp.result"
AGENTLOUPE_MCP_STATUS = "agentloupe.mcp.status"
AGENTLOUPE_MCP_METHOD = "agentloupe.mcp.method"

# LLM-as-Judge Evaluation Semantic Conventions (Phase v0.9)
GEN_AI_EVALUATION = "gen_ai.evaluation"
GEN_AI_EVALUATION_SCORE = "gen_ai.evaluation.score"
GEN_AI_EVALUATION_LABEL = "gen_ai.evaluation.label"
GEN_AI_EVALUATION_RATIONALE = "gen_ai.evaluation.rationale"
GEN_AI_EVALUATION_RUBRIC = "gen_ai.evaluation.rubric"
GEN_AI_EVALUATION_MODEL = "gen_ai.evaluation.model"
AGENTLOUPE_JUDGE_NAME = "agentloupe.judge.name"
AGENTLOUPE_TARGET_SPAN_ID = "agentloupe.target_span_id"


class GenAiOperationName(str, Enum):
    """Common GenAI operation names."""
    CHAT = "chat"
    COMPLETION = "completion"
    TEXT_COMPLETION = "text_completion"
    EMBEDDINGS = "embeddings"
    GENERATE_CONTENT = "generate_content"
    EXECUTE_TOOL = "execute_tool"


class GenAiSystem(str, Enum):
    """Common GenAI system / provider names."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    VERTEX_AI = "vertex_ai"
    GEMINI = "gemini"
    OLLAMA = "ollama"
    COHERE = "cohere"
    AWS_BEDROCK = "aws_bedrock"
    MISTRAL = "mistral"
    AZURE_OPENAI = "azure_openai"
    GROQ = "groq"
    LANGGRAPH = "langgraph"
    PYDANTIC_AI = "pydantic_ai"
    CREW_AI = "crewai"
    MCP = "mcp"
