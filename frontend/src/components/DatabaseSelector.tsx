import type { DatabaseInfo } from "../api/types";

interface Props {
  databases: DatabaseInfo[];
  value: string;
  onChange: (name: string) => void;
  disabled?: boolean;
}

export function DatabaseSelector({ databases, value, onChange, disabled }: Props) {
  const selected = databases.find((db) => db.name === value);
  return (
    <div>
      <label
        htmlFor="database"
        className="block font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft"
      >
        Database
      </label>
      <select
        id="database"
        className="mt-2 w-full appearance-none rounded border border-line bg-surface bg-[length:11px] bg-[right_0.9rem_center] bg-no-repeat px-3 py-2.5 font-mono text-sm text-ink
          transition focus:border-accent focus:outline-none disabled:opacity-50"
        style={{
          backgroundImage:
            "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8' fill='none' stroke='%235B626B' stroke-width='1.5'%3E%3Cpath d='M1 1.5 6 6.5 11 1.5'/%3E%3C/svg%3E\")",
        }}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      >
        {databases.map((db) => (
          <option key={db.name} value={db.name}>
            {db.name} ({db.table_count} tables)
          </option>
        ))}
      </select>
      {selected && (
        <p className="mt-2 text-xs leading-relaxed text-ink-soft">{selected.description}</p>
      )}
    </div>
  );
}
