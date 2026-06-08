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
      <label htmlFor="database" className="block text-sm font-medium text-slate-700">
        Database
      </label>
      <select
        id="database"
        className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm
          focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:opacity-60"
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
      {selected && <p className="mt-1 text-xs text-slate-500">{selected.description}</p>}
    </div>
  );
}
