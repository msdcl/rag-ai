import { useEffect, useState } from "react";
import { ApiError, fetchDatabases } from "./api/client";
import type { DatabaseInfo, Visualization } from "./api/types";
import { DatabaseSelector } from "./components/DatabaseSelector";
import { QueryInput } from "./components/QueryInput";
import { ResultTypeSelector } from "./components/ResultTypeSelector";
import { ResultView } from "./components/ResultView";
import { SqlDisplay } from "./components/SqlDisplay";
import { useQuery } from "./hooks/useQuery";

export default function App() {
  const [databases, setDatabases] = useState<DatabaseInfo[]>([]);
  const [database, setDatabase] = useState<string>("");
  const [resultType, setResultType] = useState<Visualization>("auto");
  const [loadError, setLoadError] = useState<string | null>(null);

  const query = useQuery();

  useEffect(() => {
    fetchDatabases()
      .then((dbs) => {
        setDatabases(dbs);
        if (dbs.length > 0) setDatabase(dbs[0].name);
      })
      .catch((error: unknown) => {
        setLoadError(error instanceof ApiError ? error.message : "Failed to load databases.");
      });
  }, []);

  const handleSubmit = (question: string) => {
    if (database) void query.submit(database, question, resultType);
  };

  const selectedDb = databases.find((db) => db.name === database);

  return (
    <div className="mx-auto w-full max-w-[1760px] px-4 py-7 sm:px-6 sm:py-9 lg:px-10">
      <header className="mb-7">
        <p className="font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
          Retrieval-augmented · natural language → SQL
        </p>
        <h1 className="mt-2 font-display text-3xl font-bold leading-none tracking-tight text-ink sm:text-[2.6rem]">
          Ask Your Database
        </h1>
        <p className="mt-3 max-w-xl text-sm leading-relaxed text-ink-soft">
          Type a question in plain English. The retriever grounds it in your schema, the model
          writes the SQL, and every step of its work stays on screen.
        </p>
      </header>

      {/* The page as a single framed instrument: a database client window. */}
      <div className="overflow-hidden rounded border border-line bg-surface shadow-[0_1px_0_rgba(24,27,33,0.04),0_18px_40px_-28px_rgba(24,27,33,0.45)]">
        <StatusBar db={selectedDb} status={query.status} />

        {loadError && (
          <div className="border-b border-line bg-danger/5 px-5 py-3 font-mono text-xs text-danger">
            ! {loadError}
          </div>
        )}

        <div className="grid md:grid-cols-[330px_minmax(0,1fr)]">
          <aside className="min-w-0 space-y-7 border-b border-line p-5 md:border-b-0 md:border-r sm:p-6">
            <DatabaseSelector
              databases={databases}
              value={database}
              onChange={setDatabase}
              disabled={query.status === "loading"}
            />
            <ResultTypeSelector
              value={resultType}
              onChange={setResultType}
              disabled={query.status === "loading"}
            />
            <QueryInput onSubmit={handleSubmit} loading={query.status === "loading"} />
          </aside>

          <main className="min-h-[420px] min-w-0 p-5 sm:p-6">
            {query.status === "idle" && <IdleGuide />}
            {query.status === "loading" && <LoadingState />}
            {query.status === "error" && (
              <div className="rounded border border-danger/30 bg-danger/5 p-4">
                <p className="font-mono text-[11px] uppercase tracking-eyebrow text-danger">
                  Query failed
                </p>
                <p className="mt-1.5 text-sm text-ink">{query.error}</p>
              </div>
            )}
            {query.status === "success" && query.data && (
              <div className="result-in space-y-6">
                <div>
                  <p className="font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
                    Result · {query.data.visualization}
                  </p>
                  <p className="mt-1 font-display text-lg leading-snug text-ink">
                    {query.data.question}
                  </p>
                </div>
                <ResultView response={query.data} />
                <hr className="border-line" />
                <SqlDisplay response={query.data} />
              </div>
            )}
          </main>
        </div>
      </div>
    </div>
  );
}

function StatusBar({
  db,
  status,
}: {
  db?: DatabaseInfo;
  status: "idle" | "loading" | "success" | "error";
}) {
  const label =
    status === "loading"
      ? "running"
      : status === "error"
        ? "error"
        : status === "success"
          ? "ready"
          : "connected";
  const dotClass =
    status === "error" ? "bg-danger" : status === "loading" ? "bg-accent" : "bg-data status-pulse";
  return (
    <div className="flex items-center gap-3 border-b border-line bg-ink px-4 py-2.5 text-surface">
      <div className="flex items-center gap-1.5" aria-hidden="true">
        <span className="h-2.5 w-2.5 rounded-full bg-danger/80" />
        <span className="h-2.5 w-2.5 rounded-full bg-[#E8B974]/80" />
        <span className="h-2.5 w-2.5 rounded-full bg-data/80" />
      </div>
      <span className="ml-1 font-mono text-xs text-surface/60">
        {db ? `${db.name} · ${db.table_count} tables` : "no database"}
      </span>
      <span className="ml-auto flex items-center gap-2 font-mono text-[11px] uppercase tracking-wide text-surface/70">
        <span className={`h-2 w-2 rounded-full ${dotClass}`} />
        {label}
      </span>
    </div>
  );
}

// The RAG flow is a genuine ordered sequence, so the idle panel teaches it as
// a numbered, color-coded pipeline — and fills the space with something useful.
const STEPS = [
  {
    n: "01",
    title: "Retrieve",
    desc: "Your question is embedded and matched against the schema. Only the most relevant tables are pulled into context.",
    dot: "bg-teal",
    tint: "bg-teal/10",
    text: "text-teal",
    icon: (
      <>
        <circle cx="11" cy="11" r="6" stroke="currentColor" strokeWidth="1.8" />
        <path d="m20 20-4-4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </>
    ),
  },
  {
    n: "02",
    title: "Generate",
    desc: "The model writes SQL grounded in those tables — real columns and joins, nothing invented.",
    dot: "bg-accent",
    tint: "bg-accent/10",
    text: "text-accent",
    icon: (
      <>
        <path d="m9 8-5 4 5 4M15 8l5 4-5 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </>
    ),
  },
  {
    n: "03",
    title: "Execute",
    desc: "The query runs against the database and the result renders as whatever fits: a chart, a table, or a single number.",
    dot: "bg-amber",
    tint: "bg-amber/10",
    text: "text-amber",
    icon: (
      <>
        <path d="M4 19V9M10 19V5M16 19v-7M22 19H2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </>
    ),
  },
] as const;

const CAPABILITIES: { label: string; cls: string }[] = [
  { label: "Auto", cls: "bg-accent/10 text-accent" },
  { label: "Table", cls: "bg-teal/10 text-teal" },
  { label: "Bar", cls: "bg-data/10 text-data" },
  { label: "Line", cls: "bg-amber/10 text-amber" },
  { label: "Pie", cls: "bg-rose/10 text-rose" },
  { label: "Number", cls: "bg-accent/10 text-accent" },
];

function IdleGuide() {
  return (
    <div className="flex h-full flex-col justify-center py-2">
      <p className="font-mono text-[11px] uppercase tracking-eyebrow text-accent">
        ask<span className="caret-blink">_</span> awaiting query
      </p>
      <h2 className="mt-2 font-display text-2xl font-bold leading-tight text-ink">
        How a question becomes an answer
      </h2>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-ink-soft">
        Write a question on the left and run it. Every stage of the pipeline shows its work right
        here.
      </p>

      <ol className="mt-8 grid gap-4 sm:grid-cols-3">
        {STEPS.map((step) => (
          <li
            key={step.n}
            className={`relative overflow-hidden rounded-lg border border-line ${step.tint} p-5`}
          >
            <div className="flex items-center justify-between">
              <span
                className={`flex h-11 w-11 items-center justify-center rounded-full bg-surface ${step.text}`}
              >
                <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5" aria-hidden="true">
                  {step.icon}
                </svg>
              </span>
              <span className={`font-mono text-2xl font-semibold ${step.text} opacity-50`}>
                {step.n}
              </span>
            </div>
            <h3 className="mt-4 font-display text-base font-semibold text-ink">{step.title}</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-ink-soft">{step.desc}</p>
          </li>
        ))}
      </ol>

      <div className="mt-7 border-t border-line pt-5">
        <p className="font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
          Renders results as
        </p>
        <div className="mt-2.5 flex flex-wrap gap-2">
          {CAPABILITIES.map((cap) => (
            <span
              key={cap.label}
              className={`rounded-full px-3 py-1 font-mono text-xs font-medium ${cap.cls}`}
            >
              {cap.label}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function LoadingState() {
  const stages = ["Retrieving tables", "Generating SQL", "Executing query"];
  return (
    <div className="flex h-full min-h-[360px] flex-col items-center justify-center px-6 text-center">
      <span className="h-8 w-8 animate-spin rounded-full border-2 border-line border-t-accent" />
      <p className="mt-5 font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
        Running query
      </p>
      <div className="mt-3 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 font-mono text-xs text-ink-soft/80">
        {stages.map((stage, i) => (
          <span key={stage} className="flex items-center gap-2">
            {stage}
            {i < stages.length - 1 && <span className="text-line">·</span>}
          </span>
        ))}
      </div>
    </div>
  );
}
