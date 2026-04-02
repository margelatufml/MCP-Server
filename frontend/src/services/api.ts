import type { ChatResponse, HealthStatus } from '../types';

const API_BASE = '/api';

class ApiService {
  private async request<T>(
    endpoint: string,
    options?: RequestInit
  ): Promise<T> {
    let response: Response;
    try {
      response = await fetch(`${API_BASE}${endpoint}`, {
        headers: {
          'Content-Type': 'application/json',
          ...options?.headers,
        },
        ...options,
      });
    } catch (err) {
      // Network error, DNS failure, CORS, etc.
      const msg = err instanceof Error ? err.message : String(err);
      throw new Error(`Network error on ${endpoint}: ${msg}`);
    }

    if (!response.ok) {
      let detail: string;
      try {
        const body = await response.json();
        detail = body.detail || JSON.stringify(body);
      } catch {
        const text = await response.text().catch(() => '');
        detail = text.slice(0, 200) || response.statusText || 'No response body';
      }
      throw new Error(`HTTP ${response.status} on ${endpoint}: ${detail}`);
    }

    return response.json();
  }

  async healthCheck(): Promise<HealthStatus> {
    return this.request<HealthStatus>('/health');
  }

  async chat(message: string, sessionId?: string, userId?: string): Promise<ChatResponse> {
    return this.request<ChatResponse>('/chat', {
      method: 'POST',
      body: JSON.stringify({
        message,
        session_id: sessionId,
        user_id: userId,
      }),
    });
  }

  async analyzeFile(
    file: File,
    prompt: string,
    sessionId?: string
  ): Promise<ChatResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('prompt', prompt);
    if (sessionId) {
      formData.append('session_id', sessionId);
    }

    let response: Response;
    try {
      response = await fetch(`${API_BASE}/analyze`, {
        method: 'POST',
        body: formData,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      throw new Error(`Network error uploading file: ${msg}`);
    }

    if (!response.ok) {
      let detail: string;
      try {
        const body = await response.json();
        detail = body.detail || JSON.stringify(body);
      } catch {
        const text = await response.text().catch(() => '');
        detail = text.slice(0, 200) || response.statusText || 'No response body';
      }
      throw new Error(`HTTP ${response.status} on /analyze: ${detail}`);
    }

    return response.json();
  }

  async checkPii(text: string): Promise<{
    has_pii: boolean;
    summary: Record<string, unknown>;
    redacted_text: string;
  }> {
    return this.request('/check-pii', {
      method: 'POST',
      body: JSON.stringify({ text }),
    });
  }

  async getSessionHistory(sessionId: string): Promise<{
    session_id: string;
    history: Array<{ role: string; content: string }>;
  }> {
    return this.request(`/session/${sessionId}/history`);
  }

  async resetSession(sessionId: string): Promise<{ message: string }> {
    return this.request(`/session/${sessionId}/reset`, {
      method: 'POST',
    });
  }

  async deleteSession(sessionId: string): Promise<{ message: string }> {
    return this.request(`/session/${sessionId}`, {
      method: 'DELETE',
    });
  }
}

export const api = new ApiService();

// WebSocket connection manager
export class WebSocketManager {
  private ws: WebSocket | null = null;
  private sessionId: string;
  private onMessage: (data: unknown) => void;
  private onError: (error: Event) => void;
  private onClose: () => void;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;

  constructor(
    sessionId: string,
    onMessage: (data: unknown) => void,
    onError: (error: Event) => void,
    onClose: () => void
  ) {
    this.sessionId = sessionId;
    this.onMessage = onMessage;
    this.onError = onError;
    this.onClose = onClose;
  }

  connect(): void {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/${this.sessionId}`;

    this.ws = new WebSocket(wsUrl);

    this.ws.onopen = () => {
      console.log('WebSocket connected');
      this.reconnectAttempts = 0;
    };

    this.ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        this.onMessage(data);
      } catch {
        console.error('Failed to parse WebSocket message');
      }
    };

    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
      this.onError(error);
    };

    this.ws.onclose = () => {
      console.log('WebSocket closed');
      this.onClose();
      this.attemptReconnect();
    };
  }

  private attemptReconnect(): void {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++;
      const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 10000);
      console.log(`Attempting reconnect in ${delay}ms...`);
      setTimeout(() => this.connect(), delay);
    }
  }

  send(message: string): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ message }));
    } else {
      console.error('WebSocket not connected');
    }
  }

  disconnect(): void {
    this.maxReconnectAttempts = 0;
    this.ws?.close();
  }
}
