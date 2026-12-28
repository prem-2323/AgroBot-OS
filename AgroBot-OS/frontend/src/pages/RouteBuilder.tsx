import { useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  BookOpen,
  Eye,
  Pause,
  Play,
  Plus,
  Save,
  Square,
  Trash2,
} from "lucide-react";
import { api } from "../services/api";
import { BotStateSnapshot, RouteStep } from "../types";
import {
  Action,
  Badge,
  Camera,
  Card,
  Empty,
  human,
  Notice,
  Notify,
  pct,
  SectionTitle,
  useData,
} from "../ui";

const initial: RouteStep[] = [
  { direction: "forward", speed: 30, duration: 2 },
  { direction: "right", speed: 25, duration: 1 },
  { direction: "forward", speed: 30, duration: 2 },
  { direction: "stop", speed: 0, duration: 1 },
];
const directions: RouteStep["direction"][] = [
  "forward",
  "backward",
  "left",
  "right",
  "rotate_left",
  "rotate_right",
  "stop",
];
export function RouteBuilder({
  state,
  ready,
  notify,
}: {
  state: BotStateSnapshot;
  ready: boolean;
  notify: Notify;
}) {
  const [tab, setTab] = useState<"route" | "vision">("route"),
    [name, setName] = useState("Field row practice"),
    [steps, setSteps] = useState(initial);
  const routes = useData(api.getRoutes),
    logs = useData(api.getLogs, 2000);
  const route = state.route,
    total = steps.reduce((n, s) => n + s.duration, 0);
  const update = (i: number, patch: Partial<RouteStep>) =>
    setSteps((old) => old.map((s, k) => (i === k ? { ...s, ...patch } : s)));
  const reorder = (i: number, delta: number) =>
    setSteps((old) => {
      const copy = [...old];
      const target = i + delta;
      if (target < 0 || target >= copy.length) return old;
      [copy[i], copy[target]] = [copy[target], copy[i]];
      return copy;
    });
  const canStart =
    ready &&
    !state.safety.estop_latched &&
    steps.length > 0 &&
    total <= 300 &&
    (!state.spray.active || Boolean(state.safety.allow_move_while_spraying)) &&
    name.trim().length > 0;
  return (
    <>
      <SectionTitle
        title="Autonomous Missions"
        description="Build and execute supervised timed movements or experimental camera row tracking."
        actions={
          <>
            <button
              className={
                "button " + (tab === "route" ? "primary" : "secondary")
              }
              onClick={() => setTab("route")}
            >
              <BookOpen size={15} /> Timed routes
            </button>
            <button
              className={
                "button " + (tab === "vision" ? "primary" : "secondary")
              }
              onClick={() => setTab("vision")}
            >
              <Eye size={15} /> Vision tracking
            </button>
          </>
        }
      />
      <Notice>
        Navigation is supervised. Timed routes have no measured distance or
        positioning. The camera-only prototype has no obstacle-avoidance
        sensors; keep the test area clear.
      </Notice>
      {tab === "route" ? (
        <div className="grid main-grid">
          <div className="stack">
            <Card
              title="Mission builder"
              subtitle="Set each direction, PWM percentage and duration"
              action={
                <Action
                  variant="secondary"
                  onClick={async () => {
                    await api.saveRoute(name, steps);
                    await routes.refresh();
                  }}
                  notify={notify}
                  success="Route saved"
                  disabled={route.running || !name.trim()}
                >
                  <Save size={15} /> Save route
                </Action>
              }
            >
              <label className="field">
                Mission name
                <input
                  value={name}
                  maxLength={64}
                  onChange={(e) => setName(e.target.value)}
                  disabled={route.running}
                />
              </label>
              <div
                className="route-row"
                style={{ color: "var(--muted)", fontSize: 11 }}
              >
                <span>#</span>
                <span>Direction</span>
                <span>Speed %</span>
                <span>Seconds</span>
                <span>Actions</span>
              </div>
              {steps.map((step, i) => (
                <div
                  key={i}
                  className={
                    "route-row " +
                    (route.running && route.current_step_index === i
                      ? "active"
                      : "")
                  }
                >
                  <strong>{i + 1}</strong>
                  <select
                    className="input"
                    disabled={route.running}
                    value={step.direction}
                    onChange={(e) =>
                      update(i, {
                        direction: e.target.value as RouteStep["direction"],
                      })
                    }
                  >
                    {directions.map((d) => (
                      <option key={d} value={d}>
                        {human(d)}
                      </option>
                    ))}
                  </select>
                  <input
                    className="input"
                    aria-label={"Step " + (i + 1) + " speed"}
                    type="number"
                    min={0}
                    max={state.safety.max_motor_speed}
                    disabled={route.running}
                    value={step.speed}
                    onChange={(e) => update(i, { speed: +e.target.value })}
                  />
                  <input
                    className="input"
                    aria-label={"Step " + (i + 1) + " duration"}
                    type="number"
                    min={0.5}
                    max={30}
                    step={0.5}
                    disabled={route.running}
                    value={step.duration}
                    onChange={(e) => update(i, { duration: +e.target.value })}
                  />
                  <div className="inline-actions">
                    <button
                      className="icon-button"
                      title="Move up"
                      disabled={route.running || i === 0}
                      onClick={() => reorder(i, -1)}
                    >
                      <ArrowUp size={14} />
                    </button>
                    <button
                      className="icon-button"
                      title="Move down"
                      disabled={route.running || i === steps.length - 1}
                      onClick={() => reorder(i, 1)}
                    >
                      <ArrowDown size={14} />
                    </button>
                    <button
                      className="icon-button"
                      title="Remove step"
                      disabled={route.running}
                      onClick={() =>
                        setSteps((s) => s.filter((_, k) => k !== i))
                      }
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
              <button
                className="button ghost mt"
                disabled={route.running}
                onClick={() =>
                  setSteps((s) => [
                    ...s,
                    { direction: "forward", speed: 30, duration: 2 },
                  ])
                }
              >
                <Plus size={16} /> Add movement
              </button>
              <div className="list-row">
                <div>
                  <strong>{steps.length} movements</strong>
                  <small>{total.toFixed(1)} seconds planned</small>
                </div>
                <div className="inline-actions">
                  {route.running ? (
                    <>
                      <Action
                        variant="secondary"
                        notify={notify}
                        disabled={!ready}
                        onClick={
                          route.paused ? api.resumeRoute : api.pauseRoute
                        }
                      >
                        {route.paused ? (
                          <Play size={14} />
                        ) : (
                          <Pause size={14} />
                        )}{" "}
                        {route.paused ? "Resume" : "Pause"}
                      </Action>
                      <Action
                        variant="danger"
                        notify={notify}
                        onClick={api.stopRoute}
                      >
                        <Square size={14} /> Stop
                      </Action>
                    </>
                  ) : (
                    <Action
                      notify={notify}
                      disabled={!canStart}
                      onClick={() => api.executeRoute(name, steps)}
                    >
                      <Play size={15} /> Start route
                    </Action>
                  )}
                </div>
              </div>
            </Card>
            <Card title="Mission progress">
              <div className="list-row">
                <div>
                  <strong>{route.route_name || "No active route"}</strong>
                  <small>
                    {route.running
                      ? "Step " +
                        (route.current_step_index + 1) +
                        " of " +
                        route.total_steps +
                        " · " +
                        route.step_remaining_sec +
                        "s remaining"
                      : "Ready to execute"}
                  </small>
                </div>
                <Badge
                  tone={
                    route.running ? (route.paused ? "warn" : "good") : "neutral"
                  }
                >
                  {route.running
                    ? route.paused
                      ? "Paused"
                      : "Running"
                    : "Idle"}
                </Badge>
              </div>
              <div className="progress">
                <i
                  style={{
                    width: route.running
                      ? Math.max(
                          0,
                          (route.current_step_index /
                            Math.max(1, route.total_steps)) *
                            100,
                        ) + "%"
                      : "0%",
                  }}
                />
              </div>
            </Card>
          </div>
          <div className="stack">
            <Card title="Saved routes">
              {routes.error && <Notice danger>{routes.error}</Notice>}
              {routes.data?.routes.length ? (
                routes.data.routes.map((r) => (
                  <div key={r.id} className="list-row">
                    <button
                      className="button ghost"
                      disabled={route.running}
                      onClick={() => {
                        setName(r.name);
                        setSteps(r.steps);
                      }}
                    >
                      {r.name} · {r.total_duration_sec}s
                    </button>
                    <Action
                      variant="ghost"
                      notify={notify}
                      onClick={async () => {
                        await api.deleteRoute(r.id);
                        await routes.refresh();
                      }}
                    >
                      <Trash2 size={15} />
                    </Action>
                  </div>
                ))
              ) : (
                <Empty text="No saved routes" />
              )}
            </Card>
            <Card title="Execution log">
              {logs.data?.logs
                .filter((l) => l.source === "route")
                .slice(0, 8)
                .map((l) => (
                  <div key={l.id} className="list-row">
                    <div>
                      <strong>{l.message}</strong>
                      <small>
                        {new Date(l.timestamp).toLocaleTimeString()}
                      </small>
                    </div>
                  </div>
                )) || <Empty text="Waiting for events" />}
            </Card>
          </div>
        </div>
      ) : (
        <div className="grid main-grid">
          <Card
            title="Crop-row vision overlay"
            action={
              <Badge tone={state.vision_active ? "good" : "neutral"}>
                {state.vision_active ? "Active" : "Idle"}
              </Badge>
            }
          >
            <Camera state={state} overlay large />
          </Card>
          <Card title="Vision controller">
            <div className="label-value">
              Recommended action
              <strong>{state.vision.recommended_action}</strong>
            </div>
            <div className="label-value">
              Tracking confidence<strong>{pct(state.vision.confidence)}</strong>
            </div>
            <div className="label-value">
              Steering error<strong>{state.vision.steering_error}</strong>
            </div>
            <div className="label-value">
              Status<strong>{state.vision.reason}</strong>
            </div>
            <div className="inline-actions mt">
              {state.vision_active ? (
                <Action
                  variant="danger"
                  notify={notify}
                  onClick={api.stopVision}
                >
                  <Square size={14} /> Stop vision
                </Action>
              ) : (
                <Action
                  disabled={
                    !ready || state.safety.estop_latched || state.spray.active
                  }
                  notify={notify}
                  onClick={api.startVision}
                >
                  <Play size={14} /> Start vision tracking
                </Action>
              )}
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
