import { useState } from "react";
import {
  Camera,
  Droplets,
  Play,
  ShieldCheck,
  Square,
  Timer,
  Wifi,
} from "lucide-react";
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
  pct,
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
    [confirmed, setConfirmed] = useState(false),
    [dualAutoConfirm, setDualAutoConfirm] = useState(false);
  const events = useData(api.getSprayHistory, 1500),
    patrol = state.ai_patrol,
    dualSpray = state.dual_spray,
    arduino = state.arduino || state.esp32,
    dualCam = state.cameras || state.camera,
    dualDet = state.dual_detection;
  const blocked =
    !ready ||
    state.safety.estop_latched ||
    (!state.simulation_mode && !arduino.connected);
  const bothPumpsOn = Boolean(arduino.left_pump_on && arduino.right_pump_on);
  const anyPumpOn = Boolean(
    arduino.left_pump_on || arduino.right_pump_on || state.spray.legacy_active,
  );
  return (
    <>
      <SectionTitle
        title="Smart Spraying"
        description="Dual-camera AI precision spraying, independent left/right pumps, cooldowns and patrol controls."
        actions={
          <Badge tone={state.simulation_mode ? "warn" : "good"}>
            {state.simulation_mode
              ? "Simulation · physical pumps disabled"
              : "Hardware mode · Arduino Uno"}
          </Badge>
        }
      />
      <Notice>
        Water demo only. A prediction is not a pesticide prescription. Automatic
        spraying requires explicit confirmation and clears each detection
        episode before repeating.
      </Notice>
      {arduino.last_error && <Notice danger>{arduino.last_error}</Notice>}
      <div className="grid four">
        <Metric
          label="Left Pump State"
          value={arduino.left_pump_on ? "ON" : "OFF"}
          icon={<Droplets size={19} />}
          detail={
            arduino.left_pump_on
              ? `${dualSpray?.left.remaining_sec ?? 0}s remaining`
              : dualSpray?.left.cooldown_remaining_sec
                ? `Cooldown ${dualSpray.left.cooldown_remaining_sec}s`
                : `Triggers: ${dualSpray?.left.trigger_count ?? 0}`
          }
        />
        <Metric
          label="Right Pump State"
          value={arduino.right_pump_on ? "ON" : "OFF"}
          icon={<Droplets size={19} />}
          detail={
            arduino.right_pump_on
              ? `${dualSpray?.right.remaining_sec ?? 0}s remaining`
              : dualSpray?.right.cooldown_remaining_sec
                ? `Cooldown ${dualSpray.right.cooldown_remaining_sec}s`
                : `Triggers: ${dualSpray?.right.trigger_count ?? 0}`
          }
        />
        <Metric
          label="Auto Spray Decision"
          value={dualSpray?.decision || "NONE"}
          icon={<Camera size={19} />}
          detail={
            dualSpray?.auto_mode_enabled
              ? dualSpray.decision_reason
              : "Automatic mode disabled"
          }
        />
        <Metric
          label="Arduino & Interlock"
          value={
            state.safety.estop_latched
              ? "E-STOP"
              : arduino.connected
                ? "Ready"
                : "Offline"
          }
          icon={<ShieldCheck size={19} />}
          detail={`ACK: ${arduino.last_command_ack || arduino.last_ack || "Waiting"}`}
        />
      </div>

      <Card
        title="Dual-Camera Detection & Actuator Status"
        subtitle="Live left/right camera health, AI results, both-pump state and Arduino feedback"
        className="mt"
        action={
          <div className="inline-actions">
            <Badge tone={bothPumpsOn ? "warn" : anyPumpOn ? "warn" : "neutral"}>
              Both Pumps: {bothPumpsOn ? "ON" : "OFF"}
            </Badge>
            <Badge tone={arduino.connected ? "good" : "danger"}>
              <Wifi size={12} /> Arduino{" "}
              {arduino.connected ? "Connected" : "Offline"}
            </Badge>
          </div>
        }
      >
        <div className="grid two">
          <div className="stack">
            <div className="label-value">
              Left Camera
              <Badge tone={dualCam.left?.healthy ? "good" : "danger"}>
                {dualCam.left?.healthy ? "Online" : "Offline"}
              </Badge>
            </div>
            <div className="label-value">
              Left Disease Result
              <strong>
                {dualDet?.left.condition
                  ? human(dualDet.left.condition)
                  : human(dualDet?.left.status)}
              </strong>
            </div>
            <div className="label-value">
              Left Confidence
              <strong>{pct(dualDet?.left.confidence)}</strong>
            </div>
            <div className="label-value">
              Left Cooldown / Max Pulse
              <strong>
                {dualSpray?.left.cooldown_remaining_sec ?? 0}s /{" "}
                {state.safety.pump_max_duration_sec}s
              </strong>
            </div>
          </div>
          <div className="stack">
            <div className="label-value">
              Right Camera
              <Badge tone={dualCam.right?.healthy ? "good" : "danger"}>
                {dualCam.right?.healthy ? "Online" : "Offline"}
              </Badge>
            </div>
            <div className="label-value">
              Right Disease Result
              <strong>
                {dualDet?.right.condition
                  ? human(dualDet.right.condition)
                  : human(dualDet?.right.status)}
              </strong>
            </div>
            <div className="label-value">
              Right Confidence
              <strong>{pct(dualDet?.right.confidence)}</strong>
            </div>
            <div className="label-value">
              Right Cooldown / Emergency Stop
              <strong>
                {dualSpray?.right.cooldown_remaining_sec ?? 0}s ·{" "}
                {state.safety.estop_latched ? "LATCHED" : "Clear"}
              </strong>
            </div>
          </div>
        </div>
      </Card>
      <div className="grid two mt">
        <Card
          title="Manual water spray"
          subtitle="Choose a bounded activation interval"
        >
          <label className="field">
            Spray duration (seconds, firmware cap 5s / max{" "}
            {state.safety.pump_max_duration_sec}s)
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
                Boolean(dualSpray?.auto_mode_enabled) ||
                Boolean(state.spray.legacy_active) ||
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
                await api.sprayStop();
              }}
            >
              <Square size={15} /> Stop spray
            </Action>
          </div>
          <div className="label-value mt">
            <Timer size={14} /> Configurable cooldown
            <strong>{dualSpray?.cooldown_sec ?? 4}s</strong>
          </div>
          <div
            style={{
              marginTop: 14,
              paddingTop: 12,
              borderTop: "1px solid var(--border)",
            }}
          >
            <div className="label-value">
              Dual-camera decision
              <Badge tone={dualSpray?.decision === "NONE" ? "neutral" : "warn"}>
                {dualSpray?.decision || "NONE"}
              </Badge>
            </div>
            <div className="label-value">
              Arduino ACK
              <strong>{state.esp32.last_command_ack || "Waiting"}</strong>
            </div>
            <div className="inline-actions mt">
              <Action
                variant="secondary"
                disabled={
                  blocked ||
                  Boolean(dualSpray?.auto_mode_enabled) ||
                  Boolean(dualSpray?.left.active)
                }
                notify={notify}
                onClick={() => api.sprayLeft(duration)}
                success="Left pump command acknowledged"
              >
                <Droplets size={14} /> Left Pump
              </Action>
              <Action
                variant="secondary"
                disabled={
                  blocked ||
                  Boolean(dualSpray?.auto_mode_enabled) ||
                  Boolean(dualSpray?.right.active)
                }
                notify={notify}
                onClick={() => api.sprayRight(duration)}
                success="Right pump command acknowledged"
              >
                <Droplets size={14} /> Right Pump
              </Action>
              <Action
                variant="secondary"
                disabled={
                  blocked ||
                  Boolean(dualSpray?.auto_mode_enabled) ||
                  Boolean(dualSpray?.any_active)
                }
                notify={notify}
                onClick={() => api.sprayBoth(duration)}
                success="Both pumps command acknowledged"
              >
                <Droplets size={14} /> Both Pumps
              </Action>
            </div>
            {!dualSpray?.auto_mode_enabled ? (
              <div className="mt">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={dualAutoConfirm}
                    onChange={(e) => setDualAutoConfirm(e.target.checked)}
                  />{" "}
                  Confirm automatic dual-camera precision spraying
                </label>
                <div className="inline-actions mt">
                  <Action
                    disabled={blocked || !dualAutoConfirm}
                    notify={notify}
                    onClick={() =>
                      api.setSprayAutoMode({
                        enabled: true,
                        confirmed: dualAutoConfirm,
                        pulse_duration_sec: duration,
                      })
                    }
                    success="Dual-camera auto spray enabled"
                  >
                    <Play size={14} /> Enable auto side-spray
                  </Action>
                </div>
              </div>
            ) : (
              <div className="inline-actions mt">
                <Action
                  variant="danger"
                  notify={notify}
                  onClick={() =>
                    api.setSprayAutoMode({ enabled: false, confirmed: true })
                  }
                  success="Dual-camera auto spray disabled"
                >
                  <Square size={14} /> Disable auto side-spray
                </Action>
              </div>
            )}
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
                disabled={
                  blocked ||
                  (auto && !confirmed) ||
                  state.spray.active ||
                  Boolean(dualSpray?.auto_mode_enabled)
                }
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
                  <th>Side</th>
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
                    <td>{human(e.side || "both")}</td>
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
