import { useState } from "react";
import { Droplets, Play, ShieldCheck, Square, Timer } from "lucide-react";
import { api } from "../services/api";
import { BotStateSnapshot } from "../types";
import {
  Action,
  Badge,
  Card,
  date,
  Empty,
  human,
  Metric,
  Notice,
  Notify,
  SectionTitle,
  useData,
} from "../ui";

export function SmartSpraying({
  state,
  ready,
  notify,
}: {
  state: BotStateSnapshot;
  ready: boolean;
  notify: Notify;
}) {
  const [duration, setDuration] = useState(2),
    [moveSpeed, setMoveSpeed] = useState(28),
    [moveTime, setMoveTime] = useState(2),
    [cycles, setCycles] = useState(5),
    [auto, setAuto] = useState(false),
    [confirmed, setConfirmed] = useState(false);
  const events = useData(api.getSprayHistory, 1500),
    patrol = state.ai_patrol;
  const blocked = !ready || state.safety.estop_latched;
  return (
    <>
      <SectionTitle
        title="Smart Spraying"
        description="Supervised water-only demonstration with independent activation limits and patrol controls."
        actions={
          <Badge tone={state.simulation_mode ? "warn" : "good"}>
            {state.simulation_mode
              ? "Simulation · physical relay disabled"
              : "Hardware mode"}
          </Badge>
        }
      />
      <Notice>
        Water demo only. A prediction is not a pesticide prescription. Automatic
        spraying requires explicit confirmation. Requested commands are logged
        separately from physical delivery.
      </Notice>
      <div className="grid three">
        <Metric
          label="Spray request"
          value={state.spray.active ? "Active" : "Idle"}
          icon={<Droplets size={20} />}
          detail={
            state.simulation_mode ? "Simulated activity" : "Relay command state"
          }
        />
        <Metric
          label="Maximum activation"
          value={state.safety.pump_max_duration_sec + "s"}
          icon={<Timer size={20} />}
          detail="Software limit · firmware hard cap 5s"
        />
        <Metric
          label="Interlock"
          value={state.safety.estop_latched ? "Latched" : "Clear"}
          icon={<ShieldCheck size={20} />}
          detail={
            state.esp32.connected
              ? "Controller connection available"
              : "Controller offline"
          }
        />
      </div>
      <div className="grid two mt">
        <Card
          title="Manual water spray"
          subtitle="Choose a bounded activation interval"
        >
          <label className="field">
            Spray duration (seconds)
            <input
              type="number"
              min={0.5}
              max={state.safety.pump_max_duration_sec}
              step={0.5}
              value={duration}
              onChange={(e) => setDuration(+e.target.value)}
            />
          </label>
          <div className="inline-actions mt">
            <Action
              disabled={
                blocked ||
                state.spray.active ||
                patrol.running ||
                state.route.running ||
                state.vision_active
              }
              notify={notify}
              onClick={() => api.setPump(true, duration)}
            >
              <Droplets size={16} />{" "}
              {state.simulation_mode ? "Simulate spray" : "Request water spray"}
            </Action>
            <Action
              variant="danger"
              notify={notify}
              onClick={async () => {
                if (patrol.running) await api.stopAiPatrol();
                await api.setPump(false);
              }}
            >
              <Square size={15} /> Stop spray
            </Action>
          </div>
        </Card>
        <Card
          title="Patrol configuration"
          subtitle="Inspect, wait for approval, then move to the next plant"
        >
          <div className="fields">
            <label className="field">
              Move speed (%)
              <input
                type="number"
                min={10}
                max={state.safety.max_motor_speed}
                value={moveSpeed}
                onChange={(e) => setMoveSpeed(+e.target.value)}
                disabled={patrol.running}
              />
            </label>
            <label className="field">
              Move duration (s)
              <input
                type="number"
                min={0.5}
                max={15}
                step={0.5}
                value={moveTime}
                onChange={(e) => setMoveTime(+e.target.value)}
                disabled={patrol.running}
              />
            </label>
            <label className="field">
              Inspection cycles
              <input
                type="number"
                min={1}
                max={50}
                value={cycles}
                onChange={(e) => setCycles(+e.target.value)}
                disabled={patrol.running}
              />
            </label>
            <label className="field">
              Spray duration (s)
              <input
                type="number"
                min={0.5}
                max={state.safety.pump_max_duration_sec}
                step={0.5}
                value={duration}
                onChange={(e) => setDuration(+e.target.value)}
                disabled={patrol.running}
              />
            </label>
          </div>
          <label className="check mt">
            <input
              type="checkbox"
              checked={auto}
              disabled={patrol.running}
              onChange={(e) => {
                setAuto(e.target.checked);
                setConfirmed(false);
              }}
            />{" "}
            Enable automatic water requests
          </label>
          {auto && (
            <label className="check mt">
              <input
                type="checkbox"
                checked={confirmed}
                disabled={patrol.running}
                onChange={(e) => setConfirmed(e.target.checked)}
              />{" "}
              I confirm the water-only demonstration and supervised test area.
            </label>
          )}
          <div className="inline-actions mt">
            {patrol.running ? (
              <Action
                variant="danger"
                notify={notify}
                onClick={api.stopAiPatrol}
              >
                <Square size={15} /> Stop patrol
              </Action>
            ) : (
              <Action
                disabled={blocked || (auto && !confirmed) || state.spray.active}
                notify={notify}
                onClick={() =>
                  api.startAiPatrol({
                    move_duration_sec: moveTime,
                    move_speed: moveSpeed,
                    spray_duration_sec: duration,
                    max_cycles: cycles,
                    auto_spray_water: auto,
                    auto_spray_confirmed: confirmed,
                  })
                }
              >
                <Play size={15} /> Start patrol
              </Action>
            )}
          </div>
        </Card>
      </div>
      <Card
        title="Patrol progress"
        className="mt"
        action={
          <Badge tone={patrol.running ? "good" : "neutral"}>
            {human(patrol.phase)}
          </Badge>
        }
      >
        <div className="list-row">
          <div>
            <strong>{patrol.message}</strong>
            <small>
              Cycle {patrol.cycle} / {patrol.max_cycles || cycles}
            </small>
          </div>
          <span>
            {patrol.last_inspection?.condition
              ? human(patrol.last_inspection.condition)
              : ""}
          </span>
        </div>
        <div className="progress">
          <i
            style={{
              width:
                (patrol.cycle / Math.max(1, patrol.max_cycles)) * 100 + "%",
            }}
          />
        </div>
        {patrol.phase === "awaiting_spray_approval" && (
          <div className="inline-actions mt">
            <Action
              disabled={blocked}
              onClick={() => api.respondAiPatrol("spray")}
              notify={notify}
            >
              <Droplets size={15} /> Approve water request
            </Action>
            <Action
              variant="secondary"
              disabled={blocked}
              onClick={() => api.respondAiPatrol("skip")}
              notify={notify}
            >
              Skip & move
            </Action>
          </div>
        )}
        {state.ai.last_result?.condition &&
          state.ai.last_result.condition !== "Healthy" &&
          state.ai.last_result.inspection_id &&
          !patrol.running && (
            <div className="inline-actions mt">
              <Action
                disabled={
                  blocked ||
                  state.spray.active ||
                  (!state.simulation_mode &&
                    (state.ai.last_result.source !== "camera" ||
                      state.ai.last_result.simulation === true))
                }
                onClick={() =>
                  api.approveSpray(
                    state.ai.last_result!.inspection_id!,
                    duration,
                  )
                }
                notify={notify}
              >
                Request water for latest inspection
              </Action>
            </div>
          )}
      </Card>
      <Card title="Spray activity" className="mt">
        {events.error && <Notice danger>{events.error}</Notice>}
        {events.data?.events.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Action</th>
                  <th>Environment</th>
                  <th>Requested duration</th>
                  <th>Inspection</th>
                </tr>
              </thead>
              <tbody>
                {events.data.events.map((e) => (
                  <tr key={e.id}>
                    <td>{date(e.timestamp)}</td>
                    <td>{human(e.action)}</td>
                    <td>{e.simulation ? "Simulation" : "Hardware command"}</td>
                    <td>
                      {e.duration_sec == null ? "—" : e.duration_sec + "s"}
                    </td>
                    <td>{e.inspection_id ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty text="No spray requests recorded" />
        )}
      </Card>
    </>
  );
}
