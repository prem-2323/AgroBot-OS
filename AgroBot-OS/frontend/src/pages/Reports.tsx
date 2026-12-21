import { useCallback, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  CalendarDays,
  ChartNoAxesCombined,
  Download,
  Leaf,
  Printer,
  Route,
} from "lucide-react";
import { api, assetUrl } from "../services/api";
import {
  Card,
  Empty,
  human,
  Loading,
  Metric,
  Notice,
  ResultStatus,
  SectionTitle,
  useData,
} from "../ui";
import { InspectionTable } from "./DiseaseDetection";

const labels = [
  "Common_Rust",
  "Fall_Armyworm",
  "Grasshopper",
  "Healthy",
  "Leaf_Beetle",
  "Leaf_Blight",
  "Leaf_Spot",
  "Maize_Streak_Virus",
  "no_maize_leaf",
  "uncertain",
];
export const chartTooltip = {
  backgroundColor: "var(--surface)",
  borderColor: "var(--border)",
  color: "var(--text)",
  borderRadius: 8,
};
export function Reports({ initialLabel = "" }: { initialLabel?: string }) {
  const [start, setStart] = useState(""),
    [end, setEnd] = useState(""),
    [label, setLabel] = useState(initialLabel),
    [environment, setEnvironment] = useState("");
  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (start) p.set("start", start);
    if (end) {
      const next = new Date(end + "T00:00:00Z");
      next.setUTCDate(next.getUTCDate() + 1);
      p.set("end", next.toISOString().slice(0, 10));
    }
    if (label) p.set("label", label);
    if (environment) p.set("environment", environment);
    return "?" + p.toString();
  }, [start, end, label, environment]);
  const load = useCallback(() => api.getAnalytics(query), [query]);
  const { data, error } = useData(load, 4000);
  const rows = data?.inspections || [],
    missions = data?.missions || [];
  const dist = Object.entries(
    rows.reduce<Record<string, number>>((a, r) => {
      const l = human(r.condition || r.status);
      a[l] = (a[l] || 0) + 1;
      return a;
    }, {}),
  )
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count);
  const trend = Object.entries(
    rows.reduce<Record<string, number>>((a, r) => {
      const d = r.timestamp.slice(0, 10);
      a[d] = (a[d] || 0) + 1;
      return a;
    }, {}),
  )
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([day, count]) => ({ day, count }));
  const confidence = [
    { label: "0–24%", count: 0 },
    { label: "25–49%", count: 0 },
    { label: "50–74%", count: 0 },
    { label: "75–89%", count: 0 },
    { label: "90–100%", count: 0 },
  ];
  rows
    .filter((r) => r.confidence !== null)
    .forEach((r) => {
      const c = r.confidence!;
      confidence[c < 0.25 ? 0 : c < 0.5 ? 1 : c < 0.75 ? 2 : c < 0.9 ? 3 : 4]
        .count++;
    });
  const elapsed = rows.flatMap((r) =>
    r.latency_ms == null ? [] : [r.latency_ms],
  );
  const complete = missions.filter((m) => m.status === "completed").length;
  return (
    <>
      <SectionTitle
        title="Field Analytics"
        description="Analyze actual stored inspection and mission records. Simulation and hardware entries remain identified."
        actions={
          <>
            <a
              className="button secondary"
              href={assetUrl("/api/reports/export.csv" + query)}
            >
              <Download size={15} /> Export CSV
            </a>
            <button className="button secondary" onClick={() => window.print()}>
              <Printer size={15} /> Print report
            </button>
          </>
        }
      />
      <Card
        title="Report filters"
        className="no-print"
        action={<CalendarDays size={18} color="var(--accent)" />}
      >
        <div
          className="fields"
          style={{ gridTemplateColumns: "repeat(auto-fit,minmax(140px,1fr))" }}
        >
          <label className="field">
            From
            <input
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label className="field">
            Through
            <input
              type="date"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <label className="field">
            Detection class
            <select value={label} onChange={(e) => setLabel(e.target.value)}>
              <option value="">All classes / outcomes</option>
              {labels.map((l) => (
                <option key={l} value={l}>
                  {human(l)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Environment
            <select
              value={environment}
              onChange={(e) => setEnvironment(e.target.value)}
            >
              <option value="">All environments</option>
              <option value="simulation">Simulation</option>
              <option value="hardware">Hardware</option>
              <option value="legacy">Legacy</option>
            </select>
          </label>
        </div>
      </Card>
      {error && <Notice danger>{error}</Notice>}
      {!data ? (
        <Loading />
      ) : (
        <>
          <div className="grid four mt">
            <Metric
              label="Inspections"
              value={rows.length}
              icon={<Leaf size={18} />}
              detail={
                rows.filter((r) => r.simulation === 1).length +
                " simulation records"
              }
            />
            <Metric
              label="Accepted maize"
              value={rows.filter((r) => r.status === "maize_leaf").length}
              icon={<Leaf size={18} />}
            />
            <Metric
              label="Completed missions"
              value={missions.length ? complete + " / " + missions.length : "0"}
              icon={<Route size={18} />}
            />
            <Metric
              label="Mean inference time"
              value={
                elapsed.length
                  ? (
                      elapsed.reduce((a, b) => a + b, 0) / elapsed.length
                    ).toFixed(1) + " ms"
                  : "Unavailable"
              }
              icon={<ChartNoAxesCombined size={18} />}
            />
          </div>
          <div className="grid two mt">
            <Card title="Detection distribution">
              {dist.length ? (
                <div className="chart">
                  <ResponsiveContainer>
                    <BarChart
                      layout="vertical"
                      data={dist}
                      margin={{ left: 12, right: 20 }}
                    >
                      <CartesianGrid
                        stroke="var(--border)"
                        strokeDasharray="3 3"
                      />
                      <XAxis type="number" allowDecimals={false} />
                      <YAxis type="category" dataKey="name" width={125} />
                      <Tooltip contentStyle={chartTooltip} />
                      <Bar
                        dataKey="count"
                        fill="#34d399"
                        radius={[0, 4, 4, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty text="No detections for this filter" />
              )}
            </Card>
            <Card title="Inspection trends">
              {trend.length ? (
                <div className="chart">
                  <ResponsiveContainer>
                    <LineChart data={trend}>
                      <CartesianGrid
                        stroke="var(--border)"
                        strokeDasharray="3 3"
                      />
                      <XAxis dataKey="day" />
                      <YAxis allowDecimals={false} />
                      <Tooltip contentStyle={chartTooltip} />
                      <Line dataKey="count" stroke="#34d399" strokeWidth={3} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty text="No dated inspections" />
              )}
            </Card>
            <Card title="Confidence distribution">
              {rows.length ? (
                <div className="chart">
                  <ResponsiveContainer>
                    <BarChart data={confidence}>
                      <CartesianGrid
                        stroke="var(--border)"
                        strokeDasharray="3 3"
                      />
                      <XAxis dataKey="label" />
                      <YAxis allowDecimals={false} />
                      <Tooltip contentStyle={chartTooltip} />
                      <Bar
                        dataKey="count"
                        fill="#38bdf8"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty text="No confidence records" />
              )}
            </Card>
            <Card title="Mission outcomes">
              {missions.length ? (
                Object.entries(
                  missions.reduce<Record<string, number>>((a, m) => {
                    a[m.status] = (a[m.status] || 0) + 1;
                    return a;
                  }, {}),
                ).map(([status, count]) => (
                  <div key={status} className="list-row">
                    <ResultStatus status={status} />
                    <strong>{count}</strong>
                  </div>
                ))
              ) : (
                <Empty text="No mission records" />
              )}
            </Card>
          </div>
          <Card
            title="Inspection records"
            subtitle="Newest first"
            className="mt"
          >
            <InspectionTable rows={rows} />
          </Card>
          <Card title="Mission history" className="mt">
            {missions.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Mission</th>
                      <th>Mode</th>
                      <th>Status</th>
                      <th>Started</th>
                      <th>Duration</th>
                      <th>Environment</th>
                    </tr>
                  </thead>
                  <tbody>
                    {missions.map((m) => (
                      <tr key={m.id}>
                        <td>{m.name}</td>
                        <td>{human(m.mode)}</td>
                        <td>
                          <ResultStatus status={m.status} />
                        </td>
                        <td>{new Date(m.started_at).toLocaleString()}</td>
                        <td>{m.duration_sec}s</td>
                        <td>
                          {m.simulation == null
                            ? "Legacy"
                            : m.simulation
                              ? "Simulation"
                              : "Hardware"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty text="No missions for this period" />
            )}
          </Card>
        </>
      )}
    </>
  );
}
