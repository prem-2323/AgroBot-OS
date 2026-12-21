import { OperatingMode, RouteStep } from "../types";

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("agrobot_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  getStatus: () => request<any>("/api/status"),
  setMode: (mode: OperatingMode) =>
    request<{ mode: OperatingMode }>("/api/mode", {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  moveDirection: (direction: string, speed: number) =>
    request("/api/motor/move", {
      method: "POST",
      body: JSON.stringify({ direction, speed }),
    }),
  moveDifferential: (left: number, right: number) =>
    request("/api/motor/move", {
      method: "POST",
      body: JSON.stringify({ left, right }),
    }),
  stopMotor: () => request("/api/motor/stop", { method: "POST" }),
  setPump: (on: boolean) =>
    request("/api/relay/pump", { method: "POST", body: JSON.stringify({ on }) }),
  setLight: (on: boolean) =>
    request("/api/relay/light", { method: "POST", body: JSON.stringify({ on }) }),
  triggerEstop: () => request("/api/estop", { method: "POST" }),
  resetEstop: () => request("/api/estop/reset", { method: "POST" }),

  startVision: () => request("/api/vision/start", { method: "POST" }),
  stopVision: () => request("/api/vision/stop", { method: "POST" }),

  getRoutes: () => request<{ routes: any[] }>("/api/routes"),
  saveRoute: (name: string, steps: RouteStep[]) =>
    request("/api/routes", { method: "POST", body: JSON.stringify({ name, steps }) }),
  deleteRoute: (id: number) => request(`/api/routes/${id}`, { method: "DELETE" }),
  executeRoute: (name: string, steps: RouteStep[]) =>
    request("/api/routes/execute", { method: "POST", body: JSON.stringify({ name, steps }) }),
  stopRoute: () => request("/api/routes/stop", { method: "POST" }),

  inspectLive: () => request<any>("/api/disease/inspect-live", { method: "POST" }),
  inspectUpload: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/disease/inspect-upload", {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    if (!res.ok) throw new Error("Upload inspection failed");
    return res.json();
  },
  approveSpray: (inspection_id: number, duration_sec: number) =>
    request("/api/disease/spray", {
      method: "POST",
      body: JSON.stringify({ inspection_id, duration_sec }),
    }),
  getDiseaseHistory: () => request<{ inspections: any[] }>("/api/disease/history"),
  startAiPatrol: (payload: {
    move_duration_sec: number;
    move_speed: number;
    spray_duration_sec: number;
    auto_spray_water: boolean;
    max_cycles: number;
  }) => request("/api/ai-patrol/start", { method: "POST", body: JSON.stringify(payload) }),
  stopAiPatrol: () => request("/api/ai-patrol/stop", { method: "POST" }),
  respondAiPatrol: (decision: "spray" | "skip") =>
    request("/api/ai-patrol/decision", { method: "POST", body: JSON.stringify({ decision }) }),
  getMissions: () => request<{ missions: any[] }>("/api/missions"),
  getLogs: () => request<{ logs: any[] }>("/api/logs"),
  getReportsSummary: () => request<any>("/api/reports/summary"),
  getSettings: () => request<any>("/api/settings"),
  updateSettings: (payload: Record<string, any>) =>
    request("/api/settings", { method: "POST", body: JSON.stringify(payload) }),
};
