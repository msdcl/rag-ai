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

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Ask Your Database</h1>
        <p className="mt-1 text-sm text-slate-500">
          Natural language → SQL, grounded in your schema via retrieval-augmented generation.
        </p>
      </header>

      {loadError && (
        <div className="mb-6 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {loadError}
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-[320px_1fr]">
        <aside className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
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

        <main className="min-h-[320px] rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          {query.status === "idle" && (
            <EmptyState text="Pick a database, type a question, and press Ask." />
          )}
          {query.status === "loading" && <EmptyState text="Generating SQL and running it…" />}
          {query.status === "error" && (
            <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {query.error}
            </div>
          )}
          {query.status === "success" && query.data && (
            <div className="space-y-6">
              <ResultView response={query.data} />
              <hr className="border-slate-100" />
              <SqlDisplay response={query.data} />
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function EmptyState({ text }: { text: string }) {
  return (
    <div className="flex h-full min-h-[280px] items-center justify-center">
      <p className="text-sm text-slate-400">{text}</p>
    </div>
  );
}
