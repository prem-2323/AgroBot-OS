import { useEffect, useState } from "react";
import { Download, Moon, Sun, Wifi } from "lucide-react";
import { api, backendUrl, assetUrl } from "../services/api";
import { Action, Card, Loading, Notice, Notify, SectionTitle } from "../ui";
export function Settings({
  ready,
  theme,
  setTheme,
  notify,
}: {
  ready: boolean;
  theme: string;
  setTheme: (s: string) => void;
  notify: Notify;
}) {
  const [cfg, setCfg] = useState<any>(null),
    [error, setError] = useState(""),
    [url, setUrl] = useState(backendUrl()),
    [target, setTarget] = useState("simulation"),
    [port, setPort] = useState(""),
    [baud, setBaud] = useState(115200),
    [camera, setCamera] = useState(0),
    [pin, setPin] = useState("");
  useEffect(() => {
    api
      .getSettings()
      .then((c) => {
        setCfg(c);
        setTarget(c.simulation_mode ? "simulation" : "hardware");
        setPort(c.serial_port);
        setBaud(c.serial_baud);
        setCamera(c.camera_index);
      })
      .catch((e) => setError(e.message));
  }, []);
  const downloadConfig = () => {
    if (target === "hardware" && !pin.trim()) {
      notify("Set a unique operator PIN for hardware mode", "error");
      return;
    }
    const lines = {
      AGROBOT_SIMULATION_MODE: target === "simulation" ? "true" : "false",
      AGROBOT_SERIAL_PORT: JSON.stringify(port),
      AGROBOT_SERIAL_BAUD: baud,
      AGROBOT_CAMERA_INDEX: camera,
      AGROBOT_LEFT_CAMERA_INDEX: cfg.left_camera_index ?? 0,
      AGROBOT_RIGHT_CAMERA_INDEX: cfg.right_camera_index ?? 1,
      AGROBOT_CAMERA_WIDTH: cfg.camera_width,
      AGROBOT_CAMERA_HEIGHT: cfg.camera_height,
      AGROBOT_CAMERA_FPS: cfg.camera_fps,
      AGROBOT_MAX_MOTOR_SPEED: cfg.max_motor_speed,
      AGROBOT_DEFAULT_MOTOR_SPEED: cfg.default_motor_speed,
      AGROBOT_PUMP_MAX_DURATION_SEC: cfg.pump_max_duration_sec,
      AGROBOT_CONFIDENCE_THRESHOLD: cfg.confidence_threshold,
      AGROBOT_DETECTION_STABILITY_FRAMES: cfg.detection_stability_frames ?? 2,
      AGROBOT_SPRAY_PULSE_DURATION_SEC: cfg.spray_pulse_duration_sec ?? 2.0,
      AGROBOT_SPRAY_COOLDOWN_SEC: cfg.spray_cooldown_sec ?? 4.0,
      AGROBOT_ALLOW_MOVE_WHILE_SPRAYING: cfg.allow_move_while_spraying ? "true" : "false",
      AGROBOT_VISION_MIN_CONFIDENCE: cfg.vision_min_confidence,
      AGROBOT_VISION_BASE_SPEED: cfg.vision_base_speed,
      AGROBOT_AUTH_ENABLED: target === "hardware" ? "true" : "false",
      AGROBOT_OPERATOR_PIN: JSON.stringify(pin),
    };
    if (/[\r\n"'\x60$\\]/.test(pin) || /[\r\n"'\x60$\\]/.test(port)) {
      notify(
        "Use a PIN and port without quotes, backslashes or shell metacharacters",
        "error",
      );
      return;
    }
    const blob = new Blob(
        [
          Object.entries(lines)
            .map(([k, v]) => k + "=" + v)
            .join("\n") + "\n",
        ],
        { type: "text/plain" },
      ),
      href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = ".env";
    a.click();
    URL.revokeObjectURL(href);
    notify(
      "Configuration downloaded. Place it in AgroBot-OS and restart the backend.",
    );
  };
  return (
    <>
      <SectionTitle
        title="System Settings"
        description="Configure operator preferences, runtime calibration and deployment connections."
      />
      <div className="grid two">
        <div className="stack">
          <Card title="Appearance">
            <div className="inline-actions">
              <button
                className={
                  "button " + (theme === "dark" ? "primary" : "secondary")
                }
                onClick={() => setTheme("dark")}
              >
                <Moon size={16} /> Dark
              </button>
              <button
                className={
                  "button " + (theme === "light" ? "primary" : "secondary")
                }
                onClick={() => setTheme("light")}
              >
                <Sun size={16} /> Light
              </button>
            </div>
          </Card>
          <Card
            title="Backend connection"
            action={<Wifi size={18} color="var(--accent)" />}
          >
            <label className="field">
              Backend origin (leave blank for same host)
              <input
                value={url}
                placeholder="http://rover.local:8000"
                onChange={(e) => setUrl(e.target.value)}
              />
            </label>
            <button
              className="button primary mt"
              onClick={() => {
                try {
                  let value = url.trim();
                  if (value) {
                    const p = new URL(value);
                    if (
                      !["http:", "https:"].includes(p.protocol) ||
                      p.pathname !== "/" ||
                      p.search ||
                      p.hash ||
                      p.username ||
                      p.password
                    )
                      throw new Error("Enter an HTTP(S) origin only");
                    value = p.origin;
                  }
                  localStorage.setItem("agrobot_backend", value);
                  sessionStorage.removeItem("agrobot_token");
                  location.reload();
                } catch (e) {
                  notify(
                    e instanceof Error ? e.message : "Invalid origin",
                    "error",
                  );
                }
              }}
            >
              Apply & reconnect
            </button>
            <small style={{ display: "block", marginTop: 8 }}>
              The backend must allow this dashboard's origin. Same-host
              deployment is preferred.
            </small>
          </Card>
          <Card title="Data and diagnostics">
            <div className="inline-actions">
              <a
                className="button secondary"
                href={assetUrl("/api/reports/export.csv")}
              >
                <Download size={16} /> Export inspections
              </a>
              <a
                className="button secondary"
                href={assetUrl("/docs")}
                target="_blank"
                rel="noreferrer"
              >
                API docs
              </a>
              <a
                className="button ghost"
                href={assetUrl("/api/health")}
                target="_blank"
                rel="noreferrer"
              >
                Health JSON
              </a>
            </div>
          </Card>
        </div>
        <div className="stack">
          {error && <Notice danger>{error}</Notice>}
          {!cfg ? (
            <Loading />
          ) : (
            <>
              <Card
                title="Runtime calibration"
                subtitle="Applies to this backend session; export configuration to retain values on restart"
              >
                <div className="fields">
                  {[
                    ["max_motor_speed", "Maximum motor PWM (%)", 10, 100, 1],
                    [
                      "default_motor_speed",
                      "Default motor PWM (%)",
                      10,
                      100,
                      1,
                    ],
                    ["pump_max_duration_sec", "Pump timeout (s)", 0.5, 5, 0.5],
                    [
                      "confidence_threshold",
                      "Classification threshold",
                      0.3,
                      0.99,
                      0.01,
                    ],
                    [
                      "vision_min_confidence",
                      "Minimum vision confidence",
                      0.1,
                      0.95,
                      0.05,
                    ],
                    ["vision_base_speed", "Vision base PWM (%)", 10, 60, 1],
                    [
                      "detection_stability_frames",
                      "Stability frames required",
                      1,
                      10,
                      1,
                    ],
                    [
                      "spray_pulse_duration_sec",
                      "Spray pulse duration (s)",
                      0.5,
                      5,
                      0.5,
                    ],
                    ["spray_cooldown_sec", "Spray cooldown (s)", 0.5, 30, 0.5],
                  ].map(([key, label, min, max, step]) => (
                    <label className="field" key={key}>
                      {label}
                      <input
                        type="number"
                        value={cfg[key] ?? ""}
                        min={min}
                        max={max}
                        step={step}
                        onChange={(e) =>
                          setCfg((c: any) => ({ ...c, [key]: +e.target.value }))
                        }
                      />
                    </label>
                  ))}
                </div>
                <label className="check mt">
                  <input
                    type="checkbox"
                    checked={Boolean(cfg.allow_move_while_spraying)}
                    onChange={(e) =>
                      setCfg((c: any) => ({
                        ...c,
                        allow_move_while_spraying: e.target.checked,
                      }))
                    }
                  />{" "}
                  Allow rover movement while side pumps are spraying
                </label>
                <div className="mt">
                  <Action
                    disabled={!ready}
                    notify={notify}
                    success="Calibration applied"
                    onClick={async () => {
                      const keys = [
                        "max_motor_speed",
                        "default_motor_speed",
                        "pump_max_duration_sec",
                        "confidence_threshold",
                        "vision_min_confidence",
                        "vision_base_speed",
                        "detection_stability_frames",
                        "spray_pulse_duration_sec",
                        "spray_cooldown_sec",
                        "allow_move_while_spraying",
                      ];
                      setCfg(
                        await api.updateSettings(
                          Object.fromEntries(keys.map((k) => [k, cfg[k]])),
                        ),
                      );
                    }}
                  >
                    Apply calibration
                  </Action>
                </div>
              </Card>
              <Card
                title="Deployment configuration"
                subtitle="Current mode and transport are selected at service startup"
              >
                <div className="label-value">
                  Current environment
                  <strong>
                    {cfg.simulation_mode ? "Simulation" : "Hardware"}
                  </strong>
                </div>
                <div className="label-value">
                  Heartbeat / watchdog
                  <strong>
                    {cfg.heartbeat_interval_ms} / {cfg.watchdog_timeout_ms} ms
                  </strong>
                </div>
                <div className="fields mt">
                  <label className="field">
                    Target mode
                    <select
                      value={target}
                      onChange={(e) => setTarget(e.target.value)}
                    >
                      <option value="simulation">Laptop simulation</option>
                      <option value="hardware">Raspberry Pi hardware</option>
                    </select>
                  </label>
                  <label className="field">
                    Serial port
                    <input
                      value={port}
                      onChange={(e) => setPort(e.target.value)}
                    />
                  </label>
                  <label className="field">
                    Baud rate
                    <input
                      type="number"
                      value={baud}
                      onChange={(e) => setBaud(+e.target.value)}
                    />
                  </label>
                  <label className="field">
                    Camera index
                    <input
                      type="number"
                      min={0}
                      value={camera}
                      onChange={(e) => setCamera(+e.target.value)}
                    />
                  </label>
                  <label className="field">
                    Camera width
                    <input
                      type="number"
                      min={320}
                      max={1920}
                      value={cfg.camera_width}
                      onChange={(e) =>
                        setCfg({ ...cfg, camera_width: +e.target.value })
                      }
                    />
                  </label>
                  <label className="field">
                    Camera height
                    <input
                      type="number"
                      min={240}
                      max={1080}
                      value={cfg.camera_height}
                      onChange={(e) =>
                        setCfg({ ...cfg, camera_height: +e.target.value })
                      }
                    />
                  </label>
                  {target === "hardware" && (
                    <label className="field">
                      Operator PIN (required)
                      <input
                        type="password"
                        value={pin}
                        onChange={(e) => setPin(e.target.value)}
                      />
                    </label>
                  )}
                </div>
                <button className="button primary mt" onClick={downloadConfig}>
                  <Download size={15} /> Download .env for restart
                </button>
                <small style={{ display: "block", marginTop: 8 }}>
                  Configuration is applied by restarting the service. Keep
                  hardware actuator power isolated during setup.
                </small>
              </Card>
            </>
          )}
        </div>
      </div>
    </>
  );
}
