import axios, { AxiosError } from "axios";
import type {
  DatabaseInfo,
  ProblemDetail,
  QueryRequest,
  QueryResponse,
} from "./types";

// Base URL: empty in dev (Vite proxies /api -> backend); configurable for prod.
const baseURL = import.meta.env.VITE_API_URL ?? "";

const http = axios.create({ baseURL, timeout: 60_000 });

/** A normalized, user-presentable API error. */
export class ApiError extends Error {
  readonly status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function toApiError(error: unknown): ApiError {
  const axiosError = error as AxiosError<ProblemDetail>;
  if (axiosError.response) {
    const problem = axiosError.response.data;
    const detail = problem?.detail ?? axiosError.response.statusText;
    return new ApiError(detail, axiosError.response.status);
  }
  if (axiosError.request) {
    return new ApiError("Could not reach the server. Is the backend running?", 0);
  }
  return new ApiError(axiosError.message ?? "Unexpected error", 0);
}

export async function fetchDatabases(): Promise<DatabaseInfo[]> {
  try {
    const { data } = await http.get<DatabaseInfo[]>("/api/v1/databases");
    return data;
  } catch (error) {
    throw toApiError(error);
  }
}

export async function runQuery(request: QueryRequest): Promise<QueryResponse> {
  try {
    const { data } = await http.post<QueryResponse>("/api/v1/query", request);
    return data;
  } catch (error) {
    throw toApiError(error);
  }
}
