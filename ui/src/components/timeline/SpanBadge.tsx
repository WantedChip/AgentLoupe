import React from 'react';
import { Span } from '../../types/span';
import { Bot, Cpu, Wrench, GitFork, Radio, Circle, Server } from 'lucide-react';

export type SpanCategory = 'agent' | 'llm' | 'tool' | 'chain' | 'event' | 'span' | 'mcp';

export interface SpanCategoryInfo {
  category: SpanCategory;
  label: string;
  badgeClass: string;
  barColor: string;
  barBgClass: string;
}

/**
 * Resolves the semantic category and visual metadata for a span
 * according to OpenTelemetry GenAI semantic conventions.
 */
export function getSpanCategory(span: Span): SpanCategoryInfo {
  const opName = (span.attributes?.['gen_ai.operation.name'] || '').toString().toLowerCase();
  const system = (span.attributes?.['gen_ai.system'] || '').toString().toLowerCase();
  const model = span.attributes?.['gen_ai.request.model'];
  const nodeName = span.attributes?.['agentloupe.node.name'];
  const isSubgraph = Boolean(span.attributes?.['agentloupe.subgraph']);
  const spanName = (span.name || '').toLowerCase();
  const kind = (span.kind || '').toUpperCase();

  // 1. MCP Spans (client tool_call or server tool_execution)
  if (
    system === 'mcp' ||
    Boolean(span.attributes?.['agentloupe.mcp.tool_name']) ||
    Boolean(span.attributes?.['agentloupe.mcp.server']) ||
    spanName.startsWith('mcp.') ||
    spanName.startsWith('mcp_')
  ) {
    const isServerExec = spanName === 'mcp.tool_execution' || kind === 'SERVER' || opName === 'tool_execution';
    const isClientCall = spanName === 'mcp.tool_call' || kind === 'CLIENT';
    const label = isServerExec ? 'MCP EXEC' : (isClientCall ? 'MCP CALL' : 'MCP');
    return {
      category: 'mcp',
      label,
      badgeClass: 'badge-mcp',
      barColor: '#8b5cf6', // Violet
      barBgClass: 'bar-mcp',
    };
  }

  // 2. LLM Calls (OpenAI, Anthropic, Gemini, chat, text_completion, embeddings, model request)
  if (
    opName === 'chat' ||
    opName === 'text_completion' ||
    opName === 'embeddings' ||
    model ||
    spanName.startsWith('chat ') ||
    spanName.includes('model request') ||
    spanName.includes('llm') ||
    system === 'openai' ||
    system === 'anthropic'
  ) {
    return {
      category: 'llm',
      label: opName === 'embeddings' ? 'EMBED' : 'LLM',
      badgeClass: 'badge-llm',
      barColor: '#38bdf8', // Cyan
      barBgClass: 'bar-llm',
    };
  }

  // 3. Tool Calls
  if (
    opName === 'tool' ||
    spanName.startsWith('tools.') ||
    spanName.startsWith('call tool:') ||
    spanName.includes('tool') ||
    spanName.startsWith('action')
  ) {
    return {
      category: 'tool',
      label: 'TOOL',
      badgeClass: 'badge-tool',
      barColor: '#f59e0b', // Amber
      barBgClass: 'bar-tool',
    };
  }

  // 3. Agent
  if (
    spanName.includes('agent') ||
    isSubgraph ||
    spanName.startsWith('agent run:')
  ) {
    return {
      category: 'agent',
      label: 'AGENT',
      badgeClass: 'badge-agent',
      barColor: '#a855f7', // Purple
      barBgClass: 'bar-agent',
    };
  }

  // 4. Chain / Graph Node
  if (
    nodeName ||
    spanName.includes('chain') ||
    spanName.includes('graph') ||
    spanName.includes('node')
  ) {
    return {
      category: 'chain',
      label: nodeName ? 'NODE' : 'CHAIN',
      badgeClass: 'badge-chain',
      barColor: '#10b981', // Emerald
      barBgClass: 'bar-chain',
    };
  }

  // 5. Event
  if (kind === 'EVENT' || spanName.includes('event')) {
    return {
      category: 'event',
      label: 'EVENT',
      badgeClass: 'badge-event',
      barColor: '#94a3b8', // Slate
      barBgClass: 'bar-event',
    };
  }

  // 6. Fallback / generic span
  return {
    category: 'span',
    label: kind || 'SPAN',
    badgeClass: 'badge-default',
    barColor: '#64748b', // Muted slate
    barBgClass: 'bar-default',
  };
}

interface SpanBadgeProps {
  span: Span;
  showIcon?: boolean;
}

export const SpanBadge: React.FC<SpanBadgeProps> = ({ span, showIcon = true }) => {
  const info = getSpanCategory(span);

  const renderIcon = () => {
    switch (info.category) {
      case 'mcp':
        return <Server size={12} className="span-badge-icon" />;
      case 'llm':
        return <Cpu size={12} className="span-badge-icon" />;
      case 'tool':
        return <Wrench size={12} className="span-badge-icon" />;
      case 'agent':
        return <Bot size={12} className="span-badge-icon" />;
      case 'chain':
        return <GitFork size={12} className="span-badge-icon" />;
      case 'event':
        return <Radio size={12} className="span-badge-icon" />;
      default:
        return <Circle size={10} className="span-badge-icon" />;
    }
  };

  return (
    <span className={`span-badge ${info.badgeClass}`} title={`Kind: ${info.label}`}>
      {showIcon && renderIcon()}
      <span>{info.label}</span>
    </span>
  );
};
