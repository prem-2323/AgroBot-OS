export type OperatingMode = "manual" | "route" | "vision" | "ai";

export interface TelemetryState {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  disk_percent: number;
  temperature_c: number | null;
  platform: string;
  arch: string;
}

export interface ESP32State {
  connected: boolean;
  simulation: boolean;
  port: string;
  left_speed: number;
  right_speed: number;
  pump_on: boolean;
  light_on: boolean;
  estop_latched: boolean;
  comm_timed_out: boolean;
  last_ack: string;
  last_error: string | null;
  heartbeat_count: number;
}

export interface VisionState {
  valid: boolean;
  steering_error: number;
  steering_output?: number;
  confidence: number;
  recommended_action: string;
  left_speed?: number;
  right_speed?: number;
  reason: string;
}

export interface DiseaseResult {
  inspection_id?: number;
  status: string;
  condition?: string | null;
  confidence?: number;
  maize_leaf_score?: number;
  latency_ms?: number;
  image_path?: string | null;
  timestamp?: string;
  reason?: string;
}

export interface RouteStep {
  direction: "forward" | "backward" | "left" | "right" | "rotate_left" | "rotate_right" | "stop";
  speed: number;
  duration: number;
}

export interface SavedRoute {
  id: number;
  name: string;
  steps: RouteStep[];
  total_duration_sec: number;
  created_at: string;
  updated_at: string;
}

export interface InspectionRecord {
  id: number;
  timestamp: string;
  status: string;
  condition: string | null;
  confidence: number | null;
  maize_leaf_score: number | null;
  image_path: string | null;
  sprayed: number;
  spray_duration_sec: number;
  notes: string | null;
}

export interface MissionRecord {
  id: number;
  name: string;
  mode: string;
  status: string;
  started_at: string;
  ended_at: string | null;
  duration_sec: number;
  notes: string | null;
}

export interface EventLogRecord {
  id: number;
  timestamp: string;
  level: string;
  source: string;
  message: string;
}

export interface BotStateSnapshot {
  app: string;
  simulation_mode: boolean;
  mode: OperatingMode;
  vision_active: boolean;
  vision: VisionState;
  esp32: ESP32State;
  safety: {
    estop_latched: boolean;
    estop_reason: string | null;
    max_motor_speed: number;
    pump_max_duration_sec: number;
  };
  camera: {
    healthy: boolean;
    simulation: boolean;
    fps: number;
    frame_age_ms: number;
    resolution: string;
    last_error: string | null;
  };
  route: {
    running: boolean;
    route_name: string | null;
    current_step_index: number;
    total_steps: number;
    step_remaining_sec: number;
  };
  ai: {
    model_loaded: boolean;
    model_name: string;
    last_result: DiseaseResult | null;
  };
  ai_patrol: {
    running: boolean;
    phase: string;
    cycle: number;
    max_cycles: number;
    auto_spray_water: boolean;
    move_speed: number;
    move_duration_sec: number;
    spray_duration_sec: number;
    last_inspection: DiseaseResult | null;
    message: string;
  };
  telemetry: TelemetryState;
}
