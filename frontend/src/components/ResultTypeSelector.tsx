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
      <span className="block font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
        Render as
      </span>
      <div
        className="mt-2 grid grid-cols-3 gap-px overflow-hidden rounded border border-line bg-line"
        role="radiogroup"
        aria-label="Result type"
      >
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
                "px-2 py-2 font-mono text-xs transition disabled:opacity-50 " +
                (active
                  ? "bg-ink text-surface"
                  : "bg-surface text-ink-soft hover:bg-paper hover:text-ink")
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
