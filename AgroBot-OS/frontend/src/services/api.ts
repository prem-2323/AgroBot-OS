import {
  OperatingMode,
  RouteStep,
  BotStateSnapshot,
  InspectionRecord,
  MissionRecord,
  EventLogRecord,
  SavedRoute,
  DiseaseResult,
} from "../types";

export const clientId =
  globalThis.crypto?.randomUUID?.() || Math.random().toString(36).slice(2);
let motionSequence = 0;
export const token = () => sessionStorage.getItem("agrobot_token");
export const backendUrl = () =>
  (localStorage.getItem("agrobot_backend") || "").replace(/\/$/, "");
export const assetUrl = (path: string) =>
  path.startsWith("/") ? backendUrl() + path : path;

function headers(json = true): HeadersInit {
  const auth = token();
  return {
    "X-AgroBot-Client": clientId,
    ...(json ? { "Content-Type": "application/json" } : {}),
    ...(auth ? { Authorization: "Bearer " + auth } : {}),
  };
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(assetUrl(url), {
    ...options,
    headers: { ...headers(), ...options.headers },
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : "Request failed (" + response.status + ")",
    );
  }
  return response.json();
}
const post = <T = unknown>(url: string, body?: unknown) =>
  request<T>(url, {
    method: "POST",
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
const motion = (url: string, body?: unknown) =>
  request(url, {
    method: "POST",
    headers: { "X-AgroBot-Sequence": String(++motionSequence) },
    ...(body === undefined
      ? { keepalive: true }
      : { body: JSON.stringify(body) }),
  });

export const api = {
  getStatus: () => request<BotStateSnapshot>("/api/status"),
  getHealth: () =>
    request<{
      auth_enabled: boolean;
      simulation: boolean;
      status: string;
      version: string;
    }>("/api/health"),
  login: (pin: string) => post<{ token: string }>("/api/auth/login", { pin }),
  heartbeat: () => post<{ active: boolean }>("/api/control/heartbeat"),
  release: () =>
    request("/api/control/release", { method: "POST", keepalive: true }),
  setMode: (mode: OperatingMode) => post("/api/mode", { mode }),
  moveDirection: (direction: string, speed: number) =>
    motion("/api/motor/move", { direction, speed }),
  moveDifferential: (left: number, right: number) =>
    motion("/api/motor/move", { left, right }),
  stopMotor: () => motion("/api/motor/stop"),
  setPump: (on: boolean, duration_sec = 2) =>
    post("/api/relay/pump", { on, duration_sec }),
  setLight: (on: boolean) => post("/api/relay/light", { on }),
  triggerEstop: () =>
    request("/api/estop", { method: "POST", keepalive: true }),
  resetEstop: () => post("/api/estop/reset"),
  startVision: () => post("/api/vision/start"),
  stopVision: () => post("/api/vision/stop"),
  getRoutes: () => request<{ routes: SavedRoute[] }>("/api/routes"),
  saveRoute: (name: string, steps: RouteStep[]) =>
    post("/api/routes", { name, steps }),
  deleteRoute: (id: number) =>
    request("/api/routes/" + id, { method: "DELETE" }),
  executeRoute: (name: string, steps: RouteStep[]) =>
    post("/api/routes/execute", { name, steps }),
  stopRoute: () => post("/api/routes/stop"),
  pauseRoute: () => post("/api/routes/pause"),
  resumeRoute: () => post("/api/routes/resume"),
  inspectLive: () => post<DiseaseResult>("/api/disease/inspect-live"),
  inspectUpload: async (file: File): Promise<DiseaseResult> => {
    const form = new FormData();
    form.append("file", file);
    const response = await fetch(assetUrl("/api/disease/inspect-upload"), {
      method: "POST",
      headers: headers(false),
      body: form,
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || "Image inspection failed");
    }
    return response.json();
  },
  approveSpray: (inspection_id: number, duration_sec: number) =>
    post("/api/disease/spray", { inspection_id, duration_sec }),
  getDiseaseHistory: () =>
    request<{ inspections: InspectionRecord[] }>("/api/disease/history"),
  startAiPatrol: (payload: {
    move_duration_sec: number;
    move_speed: number;
    spray_duration_sec: number;
    auto_spray_water: boolean;
    auto_spray_confirmed?: boolean;
    max_cycles: number;
  }) => post("/api/ai-patrol/start", payload),
  stopAiPatrol: () => post("/api/ai-patrol/stop"),
  respondAiPatrol: (decision: "spray" | "skip") =>
    post("/api/ai-patrol/decision", { decision }),
  getMissions: () => request<{ missions: MissionRecord[] }>("/api/missions"),
  getLogs: () => request<{ logs: EventLogRecord[] }>("/api/logs"),
  getReportsSummary: () =>
    request<{
      disease_stats: {
        label: string;
        count: number;
        avg_confidence: number;
        spray_count: number;
      }[];
      total_inspections: number;
      total_missions: number;
      left_diseased_count?: number;
      right_diseased_count?: number;
      both_side_detections?: number;
    }>("/api/reports/summary"),
  getAnalytics: (query = "") =>
    request<{ inspections: InspectionRecord[]; missions: MissionRecord[] }>(
      "/api/analytics" + query,
    ),
  getSprayHistory: () =>
    request<{
      events: {
        id: number;
        timestamp: string;
        simulation: number;
        action: string;
        duration_sec: number | null;
        inspection_id: number | null;
        notes: string;
        side?: string;
      }[];
    }>("/api/spray/history"),
  getCamerasStatus: () => request<any>("/api/cameras/status"),
  inspectLeftCamera: () => post<any>("/api/cameras/left/inspect"),
  inspectRightCamera: () => post<any>("/api/cameras/right/inspect"),
  setCameraSimScenario: (payload: { left?: string; right?: string }) =>
    post("/api/cameras/sim-scenario", payload),
  getSideDetectionStatus: () => request<any>("/api/detection/side-status"),
  sprayLeft: (duration_sec?: number) =>
    post("/api/spray/left", duration_sec ? { duration_sec } : {}),
  sprayRight: (duration_sec?: number) =>
    post("/api/spray/right", duration_sec ? { duration_sec } : {}),
  sprayBoth: (duration_sec?: number) =>
    post("/api/spray/both", duration_sec ? { duration_sec } : {}),
  sprayStop: () => post("/api/spray/stop"),
  getSpraySideStatus: () => request<any>("/api/spray/side-status"),
  setSprayAutoMode: (payload: {
    enabled: boolean;
    confirmed: boolean;
    pulse_duration_sec?: number;
    cooldown_sec?: number;
  }) => post("/api/spray/auto-mode", payload),
  getArduinoStatus: () => request<any>("/api/hardware/arduino"),
  getHardwareStatus: () => request<any>("/api/hardware/status"),
  getModels: () => request<any>("/api/models"),
  getSettings: () => request<any>("/api/settings"),
  updateSettings: (payload: Record<string, unknown>) =>
    post("/api/settings", payload),
};
