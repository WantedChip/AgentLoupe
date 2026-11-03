import { useEffect, useRef } from 'react';
import { SpanStreamClient } from '../lib/ws-client';
import { useSpanStore } from '../state/spanStore';
import { isStandaloneMode } from '../lib/standaloneBundle';

export function useSpanStream(url?: string) {
  const spans = useSpanStore((state) => state.spans);
  const status = useSpanStore((state) => state.status);
  const runId = useSpanStore((state) => state.runId);
  const receivedCount = useSpanStore((state) => state.receivedCount);
  const serverVersion = useSpanStore((state) => state.serverVersion);

  const addSpan = useSpanStore((state) => state.addSpan);
  const addSpans = useSpanStore((state) => state.addSpans);
  const setStatus = useSpanStore((state) => state.setStatus);
  const setServerVersion = useSpanStore((state) => state.setServerVersion);
  const clearSpans = useSpanStore((state) => state.clearSpans);

  const clientRef = useRef<SpanStreamClient | null>(null);

  useEffect(() => {
    // In standalone offline mode, do not connect WebSocket or poll
    if (isStandaloneMode()) {
      setStatus('closed');
      return;
    }

    const client = new SpanStreamClient({
      url,
      onStatusChange: (newStatus) => {
        setStatus(newStatus);
      },
      onMessage: (message) => {
        if (message.type === 'hello') {
          setServerVersion(message.version);
        } else if (message.type === 'backlog') {
          addSpans(message.data);
        } else if (message.type === 'span') {
          addSpan(message.data);
        } else if (message.type === 'spans') {
          addSpans(message.data);
        }
      },
    });

    clientRef.current = client;
    client.connect();

    return () => {
      client.disconnect();
      clientRef.current = null;
    };
  }, [url, addSpan, addSpans, setStatus, setServerVersion]);

  return {
    spans,
    status,
    runId,
    receivedCount,
    serverVersion,
    clearSpans,
    client: clientRef.current,
  };
}
