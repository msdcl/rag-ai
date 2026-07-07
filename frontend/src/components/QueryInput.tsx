import { type FormEvent, useState } from "react";

const SAMPLES = [
  "top 5 customers by total spend",
  "monthly sales trend",
  "orders by status",
  "average order value",
  "how many products are in each category",
];

interface Props {
  onSubmit: (question: string) => void;
  loading: boolean;
}

export function QueryInput({ onSubmit, loading }: Props) {
  const [question, setQuestion] = useState("");

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = question.trim();
    if (trimmed) onSubmit(trimmed);
  };

  return (
    <form onSubmit={handleSubmit}>
      <label
        htmlFor="question"
        className="block font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft"
      >
        Question
      </label>
      {/* The query prompt — a real command line for plain-English questions. */}
      <div className="mt-2 rounded border border-line bg-surface transition focus-within:border-accent">
        <div className="flex gap-2 px-3 pt-2.5">
          <span aria-hidden="true" className="select-none font-mono text-sm font-semibold text-accent">
            ask&gt;
          </span>
          <textarea
            id="question"
            rows={3}
            className="w-full resize-none bg-transparent font-mono text-sm leading-relaxed text-ink
              placeholder:text-ink-soft/50 focus:outline-none"
            placeholder="top 5 customers by total spend"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) handleSubmit(event);
            }}
          />
        </div>
      </div>

      <p className="mt-3 font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">Examples</p>
      <div className="mt-2 flex flex-col gap-px overflow-hidden rounded border border-line bg-line">
        {SAMPLES.map((sample) => (
          <button
            key={sample}
            type="button"
            className="group flex items-center gap-2 bg-surface px-2.5 py-1.5 text-left font-mono text-xs text-ink-soft transition hover:bg-paper hover:text-ink"
            onClick={() => setQuestion(sample)}
          >
            <span className="text-accent/60 group-hover:text-accent">→</span>
            {sample}
          </button>
        ))}
      </div>

      <button
        type="submit"
        disabled={loading || !question.trim()}
        className="mt-4 flex w-full items-center justify-center gap-2 rounded bg-accent px-4 py-2.5 font-mono text-sm font-semibold text-white
          transition hover:bg-accent/90 disabled:cursor-not-allowed disabled:bg-line disabled:text-ink-soft"
      >
        {loading ? (
          <>
            <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white" />
            Running…
          </>
        ) : (
          "Run query"
        )}
      </button>
      <p className="mt-2 text-center font-mono text-[11px] text-ink-soft/70">
        <kbd className="rounded border border-line bg-paper px-1">⌘</kbd>{" "}
        <kbd className="rounded border border-line bg-paper px-1">↵</kbd> to run
      </p>
    </form>
  );
}
