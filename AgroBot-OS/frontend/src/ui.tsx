import { ReactNode, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CameraOff,
  CheckCircle2,
  Circle,
  Layers,
  LoaderCircle,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { assetUrl } from "./services/api";
import { BotStateSnapshot } from "./types";
import { FieldSimulationView } from "./components/FieldSimulationView";

export type Notify = (message: string, kind?: "success" | "error") => void;
export const fmt = (n: number | null | undefined, suffix = "") =>
  n == null ? "Unavailable" : n + suffix;
export const human = (value: string | undefined | null) =>
  value
    ? value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
    : "—";
export const date = (value: string) => new Date(value).toLocaleString();
export const pct = (value: number | null | undefined) =>
  value == null ? "—" : (value * 100).toFixed(1) + "%";
export function Card({
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={"card " + className}>
      {title && (
        <div className="card-head">
          <div>
            <h2>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function SectionTitle({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="section-title">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="inline-actions">{actions}</div>
    </div>
  );
}
export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "good" | "warn" | "danger" | "neutral";
}) {
  return (
    <span className={"badge " + tone}>
      <Circle size={7} fill="currentColor" />
      {children}
    </span>
  );
}
export function Metric({
  label,
  value,
  detail,
  icon,
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="metric">
      <div className="metric-top">
        <span>{label}</span>
        <span className="metric-icon">{icon}</span>
      </div>
      <strong>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}
export function Empty({
  text = "No records yet",
  detail,
}: {
  text?: string;
  detail?: string;
}) {
  return (
    <div className="empty">
      <AlertCircle size={25} />
      <strong>{text}</strong>
      {detail && <span>{detail}</span>}
    </div>
  );
}
export function Loading() {
  return (
    <div className="skeletons">
      <div />
      <div />
      <div />
    </div>
  );
}
export function Notice({
  children,
  danger = false,
}: {
  children: ReactNode;
  danger?: boolean;
}) {
  return (
    <div className={danger ? "notice danger" : "notice"}>
      <AlertCircle size={18} />
      <div>{children}</div>
    </div>
  );
}
export function Camera({
  state,
  overlay = false,
  large = false,
  allowFullscreen = false,
}: {
  state: BotStateSnapshot;
  overlay?: boolean;
  large?: boolean;
  allowFullscreen?: boolean;
}) {
  const [failed, setFailed] = useState(false),
    [tick, setTick] = useState(0),
    [useFallback, setUseFallback] = useState(false),
    [fullscreen, setFullscreen] = useState(false);

  useEffect(() => {
    setFailed(false);
    if (!overlay && state.camera.healthy) return;
    const id = window.setInterval(
      () => {
        setTick((t) => t + 1);
        setFailed(false);
      },
      overlay ? 350 : 2500,
    );
    return () => clearInterval(id);
  }, [overlay, state.camera.healthy]);

  const usingRealLeftCam = state.cameras?.left
    ? !state.cameras.left.simulation
    : false;

  if (
    state.simulation_mode &&
    !usingRealLeftCam &&
    state.camera.healthy &&
    !useFallback
  ) {
    return (
      <FieldSimulationView
        state={state}
        overlay={overlay}
        large={large}
        allowFullscreen={allowFullscreen}
        onFallback={() => setUseFallback(true)}
      />
    );
  }

  return (
    <div>
      <div
        className={
          "camera " +
          (large ? "large " : "") +
          (fullscreen ? "fullscreen-cam" : "")
        }
      >
        {!state.camera.healthy || failed ? (
          <div className="camera-empty">
            <CameraOff />
            <span>Camera unavailable</span>
            <small>
              {state.camera.last_error || "Waiting for a fresh frame"}
            </small>
          </div>
        ) : (
          <img
            src={assetUrl(
              overlay
                ? "/api/camera/vision-overlay?t=" + tick
                : "/api/camera/stream" + (tick ? "?t=" + tick : ""),
            )}
            alt={overlay ? "Crop-row vision overlay" : "Rover camera feed"}
            onError={() => setFailed(true)}
          />
        )}
        <div className="camera-label">
          <Badge tone={state.camera.healthy ? "good" : "danger"}>
            {state.camera.healthy ? "CAM 01" : "OFFLINE"}
          </Badge>
          {usingRealLeftCam ? (
            <span>LIVE LAPTOP WEBCAM</span>
          ) : (
            state.simulation_mode && <span>SIMULATED STREAM (FALLBACK)</span>
          )}
        </div>
        <div className="camera-footer">
          <span>{state.camera.resolution}</span>
          <span>{state.camera.fps} FPS</span>
        </div>
      </div>
      {(state.simulation_mode || allowFullscreen) && (
        <div className="sim-toolbar">
          {state.simulation_mode && state.camera.healthy ? (
            <button
              type="button"
              className="button ghost"
              onClick={() => setUseFallback(false)}
            >
              <Layers size={14} /> Field simulation
            </button>
          ) : (
            <span />
          )}
          {allowFullscreen && (
            <button
              type="button"
              className="button ghost"
              onClick={() => setFullscreen((f) => !f)}
            >
              {fullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}{" "}
              {fullscreen ? "Exit fullscreen" : "Fullscreen"}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
export function useData<T>(load: () => Promise<T>, interval = 0) {
  const [data, setData] = useState<T | null>(null),
    [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setData(await load());
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [load]);
  useEffect(() => {
    void refresh();
    if (interval) {
      const id = window.setInterval(refresh, interval);
      return () => clearInterval(id);
    }
  }, [refresh, interval]);
  return { data, error, refresh };
}
export function Action({
  children,
  onClick,
  notify,
  success,
  disabled = false,
  variant = "primary",
  title,
}: {
  children: ReactNode;
  onClick: () => Promise<unknown>;
  notify: Notify;
  success?: string;
  disabled?: boolean;
  variant?: string;
  title?: string;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <button
      title={title}
      className={"button " + variant}
      disabled={busy || disabled}
      onClick={async () => {
        setBusy(true);
        try {
          await onClick();
          if (success) notify(success);
        } catch (e) {
          notify(e instanceof Error ? e.message : String(e), "error");
        } finally {
          setBusy(false);
        }
      }}
    >
      {busy && <LoaderCircle className="spin" size={15} />} {children}
    </button>
  );
}
export function ResultStatus({ status }: { status: string }) {
  return (
    <Badge
      tone={
        status === "maize_leaf" || status === "completed"
          ? "good"
          : status === "uncertain" || status === "running"
            ? "warn"
            : status === "failed" || status === "error"
              ? "danger"
              : "neutral"
      }
    >
      {human(status)}
    </Badge>
  );
}
export function Toast({
  message,
  kind,
}: {
  message: string;
  kind: "success" | "error";
}) {
  return (
    <div className={"toast " + kind} role="status">
      {kind === "success" ? (
        <CheckCircle2 size={20} />
      ) : (
        <AlertCircle size={20} />
      )}
      <span>{message}</span>
    </div>
  );
}
