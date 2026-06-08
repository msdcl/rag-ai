import { useCallback, useState } from "react";
import { ApiError, runQuery } from "../api/client";
import type { QueryResponse, Visualization } from "../api/types";

interface QueryState {
  status: "idle" | "loading" | "success" | "error";
  data: QueryResponse | null;
  error: string | null;
}

const INITIAL: QueryState = { status: "idle", data: null, error: null };

/** Manages the lifecycle (idle/loading/success/error) of a NL query request. */
export function useQuery() {
  const [state, setState] = useState<QueryState>(INITIAL);

  const submit = useCallback(
    async (database: string, question: string, resultType: Visualization) => {
      setState({ status: "loading", data: null, error: null });
      try {
        const data = await runQuery({ database, question, result_type: resultType });
        setState({ status: "success", data, error: null });
      } catch (error) {
        const message = error instanceof ApiError ? error.message : "Something went wrong.";
        setState({ status: "error", data: null, error: message });
      }
    },
    [],
  );

  const reset = useCallback(() => setState(INITIAL), []);

  return { ...state, submit, reset };
}
