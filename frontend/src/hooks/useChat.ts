import { useState, useCallback, useEffect } from 'react';
import { v4 as uuidv4 } from 'uuid';
import type { Message, ChartData, VegaLiteSpec } from '../types';
import { api } from '../services/api';

const STORAGE_KEY = 'ds-agent-sessions';

interface StoredSession {
  id: string;
  name: string;
  messages: Message[];
  createdAt: string;
  updatedAt: string;
}

export function useChat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string>(() => {
    const stored = localStorage.getItem('current-session-id');
    return stored || uuidv4();
  });
  const [sessions, setSessions] = useState<StoredSession[]>([]);

  // Load sessions from localStorage
  useEffect(() => {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      try {
        const parsed = JSON.parse(stored) as StoredSession[];
        setSessions(parsed);

        // Load current session messages
        const currentSession = parsed.find(s => s.id === sessionId);
        if (currentSession) {
          setMessages(currentSession.messages.map(m => ({
            ...m,
            timestamp: new Date(m.timestamp)
          })));
        }
      } catch {
        console.error('Failed to load sessions');
      }
    }
  }, [sessionId]);

  // Save session to localStorage
  const saveSession = useCallback((msgs: Message[]) => {
    const stored = localStorage.getItem(STORAGE_KEY);
    let allSessions: StoredSession[] = stored ? JSON.parse(stored) : [];

    const existingIndex = allSessions.findIndex(s => s.id === sessionId);
    const sessionData: StoredSession = {
      id: sessionId,
      name: msgs[0]?.content.slice(0, 50) || 'New Chat',
      messages: msgs,
      createdAt: existingIndex >= 0 ? allSessions[existingIndex].createdAt : new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    if (existingIndex >= 0) {
      allSessions[existingIndex] = sessionData;
    } else {
      allSessions.unshift(sessionData);
    }

    // Keep only last 50 sessions
    allSessions = allSessions.slice(0, 50);

    localStorage.setItem(STORAGE_KEY, JSON.stringify(allSessions));
    localStorage.setItem('current-session-id', sessionId);
    setSessions(allSessions);
  }, [sessionId]);

  // Extract charts from response
  const extractCharts = (content: string): { cleanContent: string; charts: ChartData[] } => {
    const charts: ChartData[] = [];
    let cleanContent = content;

    // Look for Vega-Lite specs in various formats
    const patterns = [
      // JSON code blocks with vega-lite or vegalite
      /```(?:vega-lite|vegalite|json)\s*\n([\s\S]*?)\n```/gi,
      // Spec objects in the response
      /\{[^{}]*"(?:\$schema|mark|encoding)"[^{}]*(?:\{[^{}]*\}[^{}]*)*\}/g,
    ];

    for (const pattern of patterns) {
      const matches = content.matchAll(pattern);
      for (const match of matches) {
        try {
          const specStr = match[1] || match[0];
          const spec = JSON.parse(specStr) as VegaLiteSpec;

          // Validate it looks like a Vega-Lite spec
          if (spec.mark || spec.layer || spec.encoding || spec.$schema?.includes('vega-lite')) {
            charts.push({
              id: uuidv4(),
              spec,
              title: spec.title as string | undefined,
            });
            cleanContent = cleanContent.replace(match[0], '[Chart rendered below]');
          }
        } catch {
          // Not valid JSON, skip
        }
      }
    }

    return { cleanContent, charts };
  };

  const sendMessage = useCallback(async (content: string, file?: File) => {
    if (!content.trim() && !file) return;

    setError(null);

    // Add user message
    const userMessage: Message = {
      id: uuidv4(),
      role: 'user',
      content: file ? `${content}\n\n📎 Attached: ${file.name}` : content,
      timestamp: new Date(),
    };

    // Add loading message
    const loadingMessage: Message = {
      id: uuidv4(),
      role: 'assistant',
      content: '',
      timestamp: new Date(),
      isLoading: true,
    };

    setMessages(prev => {
      const updated = [...prev, userMessage, loadingMessage];
      return updated;
    });
    setIsLoading(true);

    try {
      let response;

      if (file) {
        response = await api.analyzeFile(file, content, sessionId);
      } else {
        response = await api.chat(content, sessionId);
      }

      // Update session ID if returned
      if (response.session_id && response.session_id !== sessionId) {
        setSessionId(response.session_id);
      }

      // Extract charts from response
      const { cleanContent, charts } = extractCharts(response.response);

      // Replace loading message with actual response
      const assistantMessage: Message = {
        id: uuidv4(),
        role: 'assistant',
        content: cleanContent,
        timestamp: new Date(),
        piiDetected: response.pii_detected,
        charts: charts.length > 0 ? charts : undefined,
      };

      setMessages(prev => {
        const updated = prev.filter(m => !m.isLoading);
        const withResponse = [...updated, assistantMessage];
        saveSession(withResponse);
        return withResponse;
      });
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'An error occurred';
      setError(errorMessage);

      // Replace loading message with error
      const errorMsg: Message = {
        id: uuidv4(),
        role: 'assistant',
        content: `❌ Error: ${errorMessage}`,
        timestamp: new Date(),
      };

      setMessages(prev => {
        const updated = prev.filter(m => !m.isLoading);
        return [...updated, errorMsg];
      });
    } finally {
      setIsLoading(false);
    }
  }, [sessionId, saveSession]);

  const clearMessages = useCallback(() => {
    setMessages([]);
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored) {
      const allSessions = JSON.parse(stored) as StoredSession[];
      const filtered = allSessions.filter(s => s.id !== sessionId);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(filtered));
      setSessions(filtered);
    }
  }, [sessionId]);

  const newSession = useCallback(() => {
    const newId = uuidv4();
    setSessionId(newId);
    setMessages([]);
    localStorage.setItem('current-session-id', newId);
  }, []);

  const loadSession = useCallback((id: string) => {
    const session = sessions.find(s => s.id === id);
    if (session) {
      setSessionId(id);
      setMessages(session.messages.map(m => ({
        ...m,
        timestamp: new Date(m.timestamp)
      })));
      localStorage.setItem('current-session-id', id);
    }
  }, [sessions]);

  const deleteSession = useCallback((id: string) => {
    const filtered = sessions.filter(s => s.id !== id);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(filtered));
    setSessions(filtered);

    if (id === sessionId) {
      newSession();
    }
  }, [sessions, sessionId, newSession]);

  return {
    messages,
    isLoading,
    error,
    sessionId,
    sessions,
    sendMessage,
    clearMessages,
    newSession,
    loadSession,
    deleteSession,
  };
}
