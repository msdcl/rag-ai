import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { QueryResponse, Row } from "../api/types";

const ACCENT = "#5B66D6";
const COLORS = ["#5B66D6", "#3FA8A0", "#4F9D7E", "#D79B5B", "#CC7E96", "#7A86E0", "#5FB8AE", "#9B8FD4"];

const AXIS_TICK = { fontSize: 11, fontFamily: '"IBM Plex Mono", monospace', fill: "#6A7180" };
const TOOLTIP_STYLE = {
  borderRadius: 5,
  border: "1px solid #DEDCD2",
  background: "#F8F7F2",
  fontFamily: '"IBM Plex Mono", monospace',
  fontSize: 12,
  color: "#2B303B",
};

interface Props {
  response: QueryResponse;
}

export function ResultView({ response }: Props) {
  const { visualization, columns, rows } = response;

  if (rows.length === 0) {
    return (
      <p className="rounded border border-line bg-surface px-4 py-6 text-center font-mono text-xs text-ink-soft">
        0 rows returned
      </p>
    );
  }

  switch (visualization) {
    case "number":
      return <NumberView rows={rows} columns={columns} />;
    case "bar":
      return <BarView rows={rows} columns={columns} />;
    case "line":
      return <LineView rows={rows} columns={columns} />;
    case "pie":
      return <PieView rows={rows} columns={columns} />;
    default:
      return <TableView rows={rows} columns={columns} />;
  }
}

function TableView({ rows, columns }: { rows: Row[]; columns: string[] }) {
  return (
    <div className="overflow-auto rounded border border-line">
      <table className="min-w-full border-collapse font-mono text-xs">
        <thead>
          <tr className="bg-ink text-surface">
            {columns.map((col) => (
              <th
                key={col}
                className="border-r border-white/10 px-3 py-2 text-left font-medium uppercase tracking-wide last:border-r-0"
              >
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index} className="border-t border-line odd:bg-surface even:bg-paper/50 hover:bg-accent/5">
              {columns.map((col) => (
                <td
                  key={col}
                  className="border-r border-line px-3 py-1.5 tabular-nums text-ink last:border-r-0"
                >
                  {formatCell(row[col])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function NumberView({ rows, columns }: { rows: Row[]; columns: string[] }) {
  const value = rows[0]?.[columns[0]];
  return (
    <div className="rounded border border-line bg-surface px-6 py-12">
      <span className="font-mono text-[11px] uppercase tracking-eyebrow text-ink-soft">
        {columns[0]}
      </span>
      <div className="mt-3 font-display text-6xl font-bold tabular-nums leading-none text-ink">
        {formatCell(value)}
      </div>
      <span className="mt-4 block h-px w-16 bg-accent" />
    </div>
  );
}

function isIdColumn(column: string): boolean {
  const lowered = column.toLowerCase();
  return lowered === "id" || lowered.endsWith("_id");
}

function isNumericColumn(rows: Row[], column: string): boolean {
  const values = rows.map((row) => row[column]).filter((v) => v !== null && v !== undefined);
  return values.length > 0 && values.every((v) => typeof v === "number");
}

/**
 * Pick the label (x-axis) and value (y-axis) columns, mirroring the backend's
 * visualizer: the label is the first non-numeric, non-id column; the value is
 * the first numeric, non-id column. Falls back to positional columns.
 */
function pickAxes(rows: Row[], columns: string[]): { labelCol: string; valueCol: string } {
  const labelCol =
    columns.find((c) => !isNumericColumn(rows, c) && !isIdColumn(c)) ?? columns[0];
  const valueCol =
    columns.find((c) => isNumericColumn(rows, c) && !isIdColumn(c)) ??
    columns[columns.length - 1];
  return { labelCol, valueCol };
}

function chartData(rows: Row[], labelCol: string, valueCol: string) {
  return rows.map((row) => ({
    label: String(row[labelCol]),
    value: Number(row[valueCol]) || 0,
  }));
}

function BarView({ rows, columns }: { rows: Row[]; columns: string[] }) {
  const { labelCol, valueCol } = pickAxes(rows, columns);
  return (
    <ResponsiveContainer width="100%" height={320}>
      <BarChart data={chartData(rows, labelCol, valueCol)}>
        <CartesianGrid strokeDasharray="2 4" stroke="#DEDCD2" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} interval={0} angle={-20} textAnchor="end" height={64} stroke="#DEDCD2" />
        <YAxis tick={AXIS_TICK} stroke="#DEDCD2" />
        <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "rgba(91,102,214,0.08)" }} />
        <Bar dataKey="value" name={valueCol} fill={ACCENT} radius={[2, 2, 0, 0]} maxBarSize={56} />
      </BarChart>
    </ResponsiveContainer>
  );
}

function LineView({ rows, columns }: { rows: Row[]; columns: string[] }) {
  const { labelCol, valueCol } = pickAxes(rows, columns);
  return (
    <ResponsiveContainer width="100%" height={320}>
      <LineChart data={chartData(rows, labelCol, valueCol)}>
        <CartesianGrid strokeDasharray="2 4" stroke="#DEDCD2" vertical={false} />
        <XAxis dataKey="label" tick={AXIS_TICK} stroke="#DEDCD2" />
        <YAxis tick={AXIS_TICK} stroke="#DEDCD2" />
        <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ stroke: "#DEDCD2" }} />
        <Line
          type="monotone"
          dataKey="value"
          name={valueCol}
          stroke={ACCENT}
          strokeWidth={2}
          dot={{ r: 2.5, fill: ACCENT, strokeWidth: 0 }}
          activeDot={{ r: 4 }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

function PieView({ rows, columns }: { rows: Row[]; columns: string[] }) {
  const { labelCol, valueCol } = pickAxes(rows, columns);
  const data = chartData(rows, labelCol, valueCol);
  return (
    <ResponsiveContainer width="100%" height={320}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="label" outerRadius={110} innerRadius={56} paddingAngle={1.5} stroke="#F8F7F2" strokeWidth={2}>
          {data.map((_, index) => (
            <Cell key={index} fill={COLORS[index % COLORS.length]} />
          ))}
        </Pie>
        <Tooltip contentStyle={TOOLTIP_STYLE} />
        <Legend wrapperStyle={{ fontFamily: '"IBM Plex Mono", monospace', fontSize: 12 }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

function formatCell(value: Row[string]): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") {
    return Number.isInteger(value) ? value.toLocaleString() : value.toFixed(2);
  }
  return String(value);
}
