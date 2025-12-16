export interface Message {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp: Date;
  piiDetected?: boolean;
  charts?: ChartData[];
  isLoading?: boolean;
}

export interface ChartData {
  id: string;
  spec: VegaLiteSpec;
  title?: string;
}

export interface VegaLiteParam {
  name: string;
  select?: {
    type: string;
    [key: string]: unknown;
  };
  bind?: string | Record<string, unknown>;
  [key: string]: unknown;
}

export interface VegaLiteSpec {
  $schema?: string;
  title?: string;
  description?: string;
  width?: number | 'container';
  height?: number;
  data?: {
    values?: Record<string, unknown>[];
    url?: string;
    name?: string;
  };
  mark?: string | { type: string; tooltip?: boolean; [key: string]: unknown };
  encoding?: Record<string, unknown>;
  layer?: unknown[];
  params?: VegaLiteParam[];
  config?: Record<string, unknown>;
  background?: string;
  [key: string]: unknown;
}

export interface Session {
  id: string;
  name: string;
  createdAt: Date;
  updatedAt: Date;
  messageCount: number;
}

export interface UploadedFile {
  id: string;
  name: string;
  size: number;
  path: string;
  uploadedAt: Date;
}

export interface ChatResponse {
  response: string;
  session_id: string;
  pii_detected: boolean;
  pii_summary?: PIISummary;
}

export interface PIISummary {
  has_pii: boolean;
  total_detections: number;
  entity_counts: Record<string, number>;
  risk_level: 'low' | 'medium' | 'high';
}

export interface HealthStatus {
  status: string;
  version: string;
  services: Record<string, string>;
}

export interface AnalyzeRequest {
  file: File;
  prompt: string;
  sessionId?: string;
}
