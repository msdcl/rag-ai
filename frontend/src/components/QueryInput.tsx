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
      <label htmlFor="question" className="block text-sm font-medium text-slate-700">
        Ask a question
      </label>
      <textarea
        id="question"
        rows={3}
        className="mt-1 w-full resize-none rounded-md border border-slate-300 px-3 py-2 text-sm
          focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
        placeholder="e.g. top 5 customers by total spend"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) handleSubmit(event);
        }}
      />
      <div className="mt-2 flex flex-wrap gap-1.5">
        {SAMPLES.map((sample) => (
          <button
            key={sample}
            type="button"
            className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-200"
            onClick={() => setQuestion(sample)}
          >
            {sample}
          </button>
        ))}
      </div>
      <button
        type="submit"
        disabled={loading || !question.trim()}
        className="mt-3 w-full rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white
          hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {loading ? "Thinking…" : "Ask"}
      </button>
    </form>
  );
}
