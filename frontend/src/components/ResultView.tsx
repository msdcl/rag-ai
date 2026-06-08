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

const COLORS = ["#6366f1", "#22c55e", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7", "#ec4899", "#84cc16"];

interface Props {
  response: QueryResponse;
}

export function ResultView({ response }: Props) {
  const { visualization, columns, rows } = response;

  if (rows.length === 0) {
    return <p className="text-sm text-slate-500">No rows returned.</p>;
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
    <div className="overflow-auto rounded-lg border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-sm">
        <thead className="bg-slate-50">
          <tr>
            {columns.map((col) => (
              <th key={col} className="px-3 py-2 text-left font-semibold text-slate-600">
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, index) => (
            <tr key={index} className="hover:bg-slate-50">
              {columns.map((col) => (
                <td key={col} className="px-3 py-2 text-slate-700">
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
    <div className="flex flex-col items-center justify-center rounded-lg bg-indigo-50 py-12">
      <span className="text-4xl font-bold text-indigo-700">{formatCell(value)}</span>
      <span className="mt-2 text-sm text-indigo-500">{columns[0]}</span>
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
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={{ fontSize: 12 }} interval={0} angle={-20} textAnchor="end" height={60} />
        <YAxis tick={{ fontSize: 12 }} />
        <Tooltip />
        <Bar dataKey="value" name={valueCol} fill="#6366f1" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

function LineView({ rows, columns }: { rows: Row[]; columns: string[] }) {
  const { labelCol, valueCol } = pickAxes(rows, columns);
  return (
    <ResponsiveContainer width="100%" height={320}>
      <LineChart data={chartData(rows, labelCol, valueCol)}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={{ fontSize: 12 }} />
        <YAxis tick={{ fontSize: 12 }} />
        <Tooltip />
        <Line type="monotone" dataKey="value" name={valueCol} stroke="#6366f1" strokeWidth={2} dot={false} />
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
        <Pie data={data} dataKey="value" nameKey="label" outerRadius={110} label>
          {data.map((_, index) => (
            <Cell key={index} fill={COLORS[index % COLORS.length]} />
          ))}
        </Pie>
        <Tooltip />
        <Legend />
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
