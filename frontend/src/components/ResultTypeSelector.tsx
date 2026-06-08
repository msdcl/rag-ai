import type { Visualization } from "../api/types";

const OPTIONS: { value: Visualization; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "table", label: "Table" },
  { value: "bar", label: "Bar" },
  { value: "line", label: "Line" },
  { value: "pie", label: "Pie" },
  { value: "number", label: "Number" },
];

interface Props {
  value: Visualization;
  onChange: (value: Visualization) => void;
  disabled?: boolean;
}

export function ResultTypeSelector({ value, onChange, disabled }: Props) {
  return (
    <div>
      <span className="block text-sm font-medium text-slate-700">Result type</span>
      <div className="mt-1 flex flex-wrap gap-2" role="radiogroup" aria-label="Result type">
        {OPTIONS.map((option) => {
          const active = option.value === value;
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={active}
              disabled={disabled}
              onClick={() => onChange(option.value)}
              className={
                "rounded-full px-3 py-1 text-sm font-medium transition disabled:opacity-60 " +
                (active
                  ? "bg-indigo-600 text-white"
                  : "bg-white text-slate-600 ring-1 ring-slate-300 hover:bg-slate-100")
              }
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
