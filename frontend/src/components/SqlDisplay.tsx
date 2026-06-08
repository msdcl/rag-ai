import type { QueryResponse } from "../api/types";

interface Props {
  response: QueryResponse;
}

/**
 * Surfaces the inner workings of the RAG pipeline: the tables retrieval chose,
 * the generated SQL, and the token/cost/latency. Making this visible is the
 * point — it turns the app into a learning tool.
 */
export function SqlDisplay({ response }: Props) {
  const { usage } = response;
  return (
    <div className="space-y-3">
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Retrieved tables (RAG)
        </h3>
        <div className="mt-1 flex flex-wrap gap-1.5">
          {response.relevant_tables.map((table) => (
            <span
              key={table.name}
              className="rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700"
              title={`similarity ${table.score.toFixed(3)}`}
            >
              {table.name} · {table.score.toFixed(2)}
            </span>
          ))}
        </div>
      </div>

      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Generated SQL
        </h3>
        <pre className="mt-1 overflow-x-auto rounded-md bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">
          <code>{response.sql}</code>
        </pre>
      </div>

      <dl className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-500">
        <div>
          <dt className="inline font-medium text-slate-600">Rows:</dt>{" "}
          <dd className="inline">{response.row_count}</dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-600">Latency:</dt>{" "}
          <dd className="inline">{response.latency_ms.toFixed(0)} ms</dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-600">Tokens:</dt>{" "}
          <dd className="inline">
            {usage.prompt_tokens + usage.completion_tokens} chat · {usage.embedding_tokens} embed
          </dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-600">Est. cost:</dt>{" "}
          <dd className="inline">${usage.estimated_cost_usd.toFixed(6)}</dd>
        </div>
      </dl>
    </div>
  );
}
