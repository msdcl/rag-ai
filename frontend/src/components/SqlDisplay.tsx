import { type ReactNode, useState } from "react";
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
    <div className="space-y-5">
      <section>
        <h3 className="font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
          Retrieved tables
        </h3>
        <ul className="mt-2 space-y-1.5">
          {response.relevant_tables.map((table) => (
            <li key={table.name} className="flex items-center gap-3">
              <span className="w-28 shrink-0 truncate font-mono text-xs text-ink">{table.name}</span>
              <span className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-line">
                <span
                  className="absolute inset-y-0 left-0 rounded-full bg-data"
                  style={{ width: `${Math.min(100, Math.max(4, table.score * 100))}%` }}
                />
              </span>
              <span className="w-9 shrink-0 text-right font-mono text-xs tabular-nums text-data">
                {table.score.toFixed(2)}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section>
        {/* The machine's response, in its own medium: a terminal pane. */}
        <div className="overflow-hidden rounded border border-machine bg-machine">
          <div className="flex items-center justify-between border-b border-white/10 px-3 py-1.5">
            <span className="font-mono text-[11px] text-surface/50">generated.sql</span>
            <CopyButton text={response.sql} />
          </div>
          <pre className="overflow-x-auto px-3.5 py-3 font-mono text-xs leading-relaxed text-surface/90">
            <code>{highlightSql(response.sql)}</code>
          </pre>
        </div>
      </section>

      <section>
        <h3 className="font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
          Query profile
        </h3>
        <dl className="mt-2 grid grid-cols-2 divide-line overflow-hidden rounded border border-line sm:grid-cols-4 sm:divide-x">
          <Stat label="rows" value={response.row_count.toLocaleString()} />
          <Stat label="latency" value={`${response.latency_ms.toFixed(0)}ms`} />
          <Stat
            label="tokens"
            value={(usage.prompt_tokens + usage.completion_tokens).toLocaleString()}
            hint={`+${usage.embedding_tokens} embed`}
          />
          <Stat label="est. cost" value={`$${usage.estimated_cost_usd.toFixed(6)}`} />
        </dl>
      </section>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="border-b border-line px-3 py-2.5 last:border-b-0 sm:border-b-0">
      <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-ink-soft">{label}</dt>
      <dd className="mt-1 font-mono text-sm font-semibold tabular-nums text-ink">
        {value}
        {hint && <span className="ml-1 text-[10px] font-normal text-ink-soft">{hint}</span>}
      </dd>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable — no-op */
    }
  };
  return (
    <button
      type="button"
      onClick={copy}
      className="font-mono text-[11px] text-surface/50 transition hover:text-surface"
    >
      {copied ? "copied ✓" : "copy"}
    </button>
  );
}

const SQL_KEYWORDS = new Set([
  "select", "from", "where", "join", "inner", "left", "right", "outer", "full", "on",
  "group", "order", "by", "having", "limit", "offset", "as", "and", "or", "not", "in",
  "is", "null", "asc", "desc", "distinct", "count", "sum", "avg", "min", "max", "case",
  "when", "then", "else", "end", "union", "all", "with", "between", "like", "exists",
]);

/** Lightweight SQL highlighter — colors keywords, numbers, and strings. */
function highlightSql(sql: string): ReactNode[] {
  const tokens = sql.match(/'[^']*'|"[^"]*"|[A-Za-z_][\w]*|\d+(?:\.\d+)?|\s+|[^\s\w]/g) ?? [sql];
  return tokens.map((tok, i) => {
    if (/^\s+$/.test(tok)) return <span key={i}>{tok}</span>;
    if (/^['"]/.test(tok)) return <span key={i} className="sql-str">{tok}</span>;
    if (/^\d/.test(tok)) return <span key={i} className="sql-num">{tok}</span>;
    if (SQL_KEYWORDS.has(tok.toLowerCase())) return <span key={i} className="sql-kw">{tok}</span>;
    if (/^[^\s\w]$/.test(tok)) return <span key={i} className="sql-punc">{tok}</span>;
    return <span key={i}>{tok}</span>;
  });
}
