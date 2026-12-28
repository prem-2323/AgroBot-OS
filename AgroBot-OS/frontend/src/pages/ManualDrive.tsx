import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Gamepad2,
  Lightbulb,
  Square,
  RotateCcw,
  RotateCw,
  Keyboard,
  Route,
  Eye,
  Leaf,
  ShieldAlert,
} from "lucide-react";
import { api } from "../services/api";
import { BotStateSnapshot, OperatingMode } from "../types";
import {
  Action,
  Badge,
  Camera,
  Card,
  Empty,
  fmt,
  Notice,
  Notify,
  SectionTitle,
  useData,
} from "../ui";

const directions: Record<string, [number, number]> = {
  forward: [1, 1],
  backward: [-1, -1],
  left: [-0.7, 0.7],
  right: [0.7, -0.7],
  curve_left: [0.45, 1],
  curve_right: [1, 0.45],
};
const modes: { id: OperatingMode; label: string; icon: typeof Gamepad2 }[] = [
  { id: "manual", label: "Manual", icon: Gamepad2 },
  { id: "route", label: "Timed route", icon: Route },
  { id: "vision", label: "Vision guided", icon: Eye },
  { id: "ai", label: "AI crop care", icon: Leaf },
];

export function ManualDrive({
  state,
  ready,
  notify,
}: {
  state: BotStateSnapshot;
  ready: boolean;
  notify: Notify;
}) {
  const [speed, setSpeed] = useState(30),
    [knob, setKnob] = useState({ x: 0, y: 0 }),
    [activeKey, setActiveKey] = useState<string | null>(null);
  const logs = useData(api.getLogs, 3000);
  const held = useRef<[number, number] | null>(null),
    pending = useRef(false),
    timer = useRef<number | undefined>(undefined),
    stick = useRef<HTMLDivElement | null>(null);
  const enabled =
    ready &&
    !state.safety.estop_latched &&
    state.mode === "manual" &&
    (state.simulation_mode || state.esp32.connected) &&
    (!state.spray.active || Boolean(state.safety.allow_move_while_spraying));
  const enabledRef = useRef(enabled);
  enabledRef.current = enabled;
  const stop = useCallback(() => {
    const active = held.current !== null;
    held.current = null;
    setKnob({ x: 0, y: 0 });
    setActiveKey(null);
    if (timer.current !== undefined) {
      clearInterval(timer.current);
      timer.current = undefined;
    }
    if (active) void api.stopMotor().catch(() => {});
  }, []);
  const send = useCallback(async () => {
    if (!held.current || pending.current || !enabledRef.current) return;
    const [l, r] = held.current;
    pending.current = true;
    try {
      await api.moveDifferential(l, r);
      if (!held.current || !enabledRef.current) await api.stopMotor();
    } catch (e) {
      stop();
      notify(e instanceof Error ? e.message : "Movement failed", "error");
    } finally {
      pending.current = false;
    }
  }, [stop, notify]);
  const drive = useCallback(
    (l: number, r: number) => {
      if (!enabledRef.current) return;
      held.current = [Math.round(l * speed), Math.round(r * speed)];
      if (timer.current === undefined) {
        void send();
        timer.current = window.setInterval(send, 120);
      }
    },
    [speed, send],
  );
  const direct = (dir: string) => {
    const [l, r] = directions[dir];
    drive(l, r);
  };
  useEffect(() => {
    if (!enabled) stop();
  }, [enabled, stop]);
  useEffect(() => {
    const keys: Record<string, string> = {
      w: "forward",
      arrowup: "forward",
      s: "backward",
      arrowdown: "backward",
      a: "left",
      arrowleft: "left",
      d: "right",
      arrowright: "right",
    };
    const onDown = (event: KeyboardEvent) => {
      if (
        event.target instanceof HTMLInputElement ||
        event.target instanceof HTMLTextAreaElement ||
        event.target instanceof HTMLSelectElement
      )
        return;
      const key = event.key.toLowerCase();
      if (key === " ") {
        event.preventDefault();
        stop();
        return;
      }
      if (keys[key] && enabledRef.current) {
        event.preventDefault();
        if (!event.repeat) {
          setActiveKey(key);
          const [l, r] = directions[keys[key]];
          drive(l, r);
        }
      }
    };
    const onUp = (event: KeyboardEvent) => {
      if (keys[event.key.toLowerCase()]) stop();
    };
    const onVisibility = () => {
      if (document.hidden) stop();
    };
    window.addEventListener("keydown", onDown);
    window.addEventListener("keyup", onUp);
    window.addEventListener("blur", stop);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("keydown", onDown);
      window.removeEventListener("keyup", onUp);
      window.removeEventListener("blur", stop);
      document.removeEventListener("visibilitychange", onVisibility);
      stop();
    };
  }, [drive, stop]);
  const joystick = (event: React.PointerEvent<HTMLDivElement>) => {
    if (!stick.current || !enabled) return;
    const rect = stick.current.getBoundingClientRect(),
      rad = 62;
    let x = event.clientX - rect.left - rect.width / 2,
      y = event.clientY - rect.top - rect.height / 2;
    const r = Math.hypot(x, y);
    if (r > rad) {
      x = (x / r) * rad;
      y = (y / r) * rad;
    }
    setKnob({ x, y });
    drive(
      Math.max(-1, Math.min(1, (-y + x) / rad)),
      Math.max(-1, Math.min(1, (-y - x) / rad)),
    );
  };
  const lSpd = state.esp32.connected ? state.esp32.left_speed : 0;
  const rSpd = state.esp32.connected ? state.esp32.right_speed : 0;
  const dirLabel =
    lSpd === 0 && rSpd === 0
      ? "Idle"
      : lSpd > 0 && rSpd > 0
        ? Math.abs(lSpd - rSpd) < 5
          ? "Forward"
          : lSpd > rSpd
            ? "Forward Right"
            : "Forward Left"
        : lSpd < 0 && rSpd < 0
          ? "Reverse"
          : lSpd < rSpd
            ? "Rotate Left"
            : "Rotate Right";
  const safetyLogs = (logs.data?.logs || [])
    .filter(
      (l) =>
        l.level === "WARNING" ||
        l.level === "CRITICAL" ||
        l.level === "ERROR" ||
        l.source.toLowerCase().includes("safety") ||
        l.message.toLowerCase().includes("stop"),
    )
    .slice(0, 5);
  const pwmStyle = (val: number) => {
    const mag = Math.min(50, Math.abs(val) / 2);
    return val >= 0
      ? { left: "50%", width: mag + "%" }
      : { left: 50 - mag + "%", width: mag + "%" };
  };
  return (
    <>
      <SectionTitle
        title="Rover Control"
        description="Drive with a virtual joystick, keyboard or directional controls."
        actions={
          <>
            <Badge tone={enabled ? "good" : "warn"}>
              {enabled ? "Controls enabled" : "Controls locked"}
            </Badge>
            <Action
              variant="danger"
              notify={notify}
              onClick={api.triggerEstop}
              success="Emergency stop requested"
            >
              <ShieldAlert size={15} /> Emergency Stop
            </Action>
          </>
        }
      />
      {!enabled && (
        <Notice>
          Manual movement needs an active operator connection, manual mode, no
          running spray and a cleared emergency stop.
        </Notice>
      )}
      <div className="grid main-grid">
        <Card
          title="Live rover vision"
          action={
            <div className="inline-actions">
              <Badge tone="neutral">{dirLabel}</Badge>
              <Badge tone={state.esp32.connected ? "good" : "danger"}>
                Arduino {state.esp32.connected ? "online" : "offline"}
              </Badge>
            </div>
          }
        >
          <Camera state={state} large allowFullscreen />
          <div className="grid two mt">
            <div>
              <div className="label-value">
                Left PWM
                <strong>
                  {state.esp32.connected
                    ? (lSpd > 0 ? "+" : "") + lSpd + "%"
                    : "Unavailable"}
                </strong>
              </div>
              <div className="pwm-bar">
                <i className={lSpd < 0 ? "rev" : ""} style={pwmStyle(lSpd)} />
              </div>
            </div>
            <div>
              <div className="label-value">
                Right PWM
                <strong>
                  {state.esp32.connected
                    ? (rSpd > 0 ? "+" : "") + rSpd + "%"
                    : "Unavailable"}
                </strong>
              </div>
              <div className="pwm-bar">
                <i className={rSpd < 0 ? "rev" : ""} style={pwmStyle(rSpd)} />
              </div>
            </div>
          </div>
          <div className="label-value mt">
            Last acknowledgement
            <strong>{state.esp32.last_command_ack || "Waiting"}</strong>
          </div>
          <div className="label-value">
            Acknowledgement latency
            <strong>{fmt(state.esp32.ack_latency_ms, " ms")}</strong>
          </div>
          <div
            className="inline-actions mt"
            style={{ justifyContent: "space-between" }}
          >
            <span className="footer-note" style={{ marginTop: 0 }}>
              <Keyboard size={15} /> Hold WASD or arrows · Space to stop
            </span>
            <div className="inline-actions">
              {[
                { k: "w", label: "W" },
                { k: "a", label: "A" },
                { k: "s", label: "S" },
                { k: "d", label: "D" },
              ].map((item) => (
                <span
                  key={item.k}
                  className={
                    "key-pill " +
                    (activeKey === item.k ||
                    (item.k === "w" && activeKey === "arrowup") ||
                    (item.k === "s" && activeKey === "arrowdown") ||
                    (item.k === "a" && activeKey === "arrowleft") ||
                    (item.k === "d" && activeKey === "arrowright")
                      ? "active"
                      : "")
                  }
                >
                  {item.label}
                </span>
              ))}
            </div>
          </div>
        </Card>
        <div className="stack">
          <Card title="Operating mode">
            <div className="mode-grid">
              {modes.map((m) => (
                <button
                  className={
                    "mode-button " + (m.id === state.mode ? "active" : "")
                  }
                  key={m.id}
                  disabled={!ready}
                  onClick={() => {
                    stop();
                    api
                      .setMode(m.id)
                      .then(() => notify("Mode selected"))
                      .catch((e) => notify(e.message, "error"));
                  }}
                >
                  <m.icon size={17} />
                  {m.label}
                </button>
              ))}
            </div>
          </Card>
          <Card
            title="Drive controls"
            subtitle="Signed motor commands · hold to move"
          >
            <label className="field">
              Speed limit {speed}%
              <input
                type="range"
                min={10}
                max={state.safety.max_motor_speed}
                value={speed}
                onChange={(e) => {
                  stop();
                  setSpeed(+e.target.value);
                }}
              />
            </label>
            <div className="control-panel">
              <div
                ref={stick}
                className="joystick"
                role="application"
                aria-label="Virtual joystick"
                onPointerDown={(e) => {
                  if (enabled) {
                    e.currentTarget.setPointerCapture(e.pointerId);
                    joystick(e);
                  }
                }}
                onPointerMove={(e) => {
                  if (e.currentTarget.hasPointerCapture(e.pointerId))
                    joystick(e);
                }}
                onPointerUp={stop}
                onPointerCancel={stop}
                onLostPointerCapture={stop}
              >
                <div
                  className="knob"
                  style={{
                    transform: "translate(" + knob.x + "px," + knob.y + "px)",
                  }}
                />
              </div>
              <div className="d-pad">
                {[
                  { dir: "", icon: null },
                  { dir: "forward", icon: ArrowUp },
                  { dir: "", icon: null },
                  { dir: "left", icon: RotateCcw },
                  { dir: "stop", icon: Square },
                  { dir: "right", icon: RotateCw },
                  { dir: "curve_left", icon: ArrowLeft },
                  { dir: "backward", icon: ArrowDown },
                  { dir: "curve_right", icon: ArrowRight },
                ].map(({ dir, icon: Icon }, i) =>
                  Icon ? (
                    <button
                      key={i}
                      title={dir}
                      aria-label={dir}
                      disabled={dir !== "stop" && !enabled}
                      className={
                        "icon-button " + (dir === "stop" ? "button danger" : "")
                      }
                      onPointerDown={(e) => {
                        e.currentTarget.setPointerCapture(e.pointerId);
                        dir === "stop" ? stop() : direct(dir);
                      }}
                      onPointerUp={stop}
                      onPointerCancel={stop}
                      onLostPointerCapture={stop}
                    >
                      <Icon size={20} />
                    </button>
                  ) : (
                    <span key={i} />
                  ),
                )}
              </div>
            </div>
            <Action
              variant="danger"
              notify={notify}
              onClick={async () => {
                stop();
                await api.stopMotor();
              }}
            >
              <Square size={14} /> Stop movement
            </Action>
          </Card>
          <Card title="Actuators">
            <div className="inline-actions">
              <Action
                disabled={!ready}
                variant="secondary"
                notify={notify}
                onClick={() => api.setLight(!state.esp32.light_on)}
              >
                <Lightbulb size={16} /> Lights{" "}
                {state.esp32.light_on ? "on" : "off"}
              </Action>
              <Badge tone={state.spray.active ? "warn" : "neutral"}>
                Spray {state.spray.active ? "active" : "idle"}
              </Badge>
            </div>
          </Card>
        </div>
      </div>
      <Card
        title="Safety event history"
        subtitle="Watchdog, E-stop, and actuator interlock events"
        className="mt"
      >
        {safetyLogs.length ? (
          safetyLogs.map((l) => (
            <div key={l.id} className="list-row">
              <div>
                <strong>{l.message}</strong>
                <small>
                  {l.source} · {new Date(l.timestamp).toLocaleTimeString()}
                </small>
              </div>
              <Badge
                tone={
                  ["CRITICAL", "ERROR"].includes(l.level) ? "danger" : "warn"
                }
              >
                {l.level}
              </Badge>
            </div>
          ))
        ) : (
          <Empty
            text="No safety events"
            detail="Watchdog and E-stop events appear here."
          />
        )}
      </Card>
    </>
  );
}
