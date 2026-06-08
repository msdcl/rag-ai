// Wire contracts mirroring the backend Pydantic models (app/models.py).

export type Visualization = "auto" | "table" | "bar" | "line" | "pie" | "number";

export interface DatabaseInfo {
  name: string;
  description: string;
  table_count: number;
}

export interface RelevantTable {
  name: string;
  score: number;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  embedding_tokens: number;
  estimated_cost_usd: number;
}

export type Row = Record<string, string | number | boolean | null>;

export interface QueryResponse {
  database: string;
  question: string;
  sql: string;
  columns: string[];
  rows: Row[];
  row_count: number;
  visualization: Exclude<Visualization, "auto">;
  relevant_tables: RelevantTable[];
  usage: TokenUsage;
  latency_ms: number;
}

export interface QueryRequest {
  database: string;
  question: string;
  result_type: Visualization;
}

// RFC-7807-style error body returned by the backend.
export interface ProblemDetail {
  title: string;
  status: number;
  detail: string;
  details?: Record<string, unknown>;
}
