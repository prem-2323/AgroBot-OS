export type OperatingMode = "manual" | "route" | "vision" | "ai";
export type SprayDecision = "NONE" | "LEFT" | "RIGHT" | "BOTH" | "UNCERTAIN";

export interface TelemetryState {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  disk_percent: number;
  disk_free_gb: number;
  uptime_sec: number;
  temperature_c: number | null;
  platform: string;
  arch: string;
}

export interface ArduinoState {
  connected: boolean;
  simulation: boolean;
  port: string;
  baud?: number;
  left_speed: number;
  right_speed: number;
  pump_on: boolean;
  left_pump_on?: boolean;
  right_pump_on?: boolean;
  light_on: boolean;
  left_light_on?: boolean;
  right_light_on?: boolean;
  estop_latched: boolean;
  comm_timed_out: boolean;
  last_ack: string;
  last_command_ack: string;
  last_error: string | null;
  heartbeat_count: number;
  last_heartbeat_iso?: string | null;
  ack_latency_ms: number | null;
  reconnect_count?: number;
}

export type ESP32State = ArduinoState;

export interface DualCameraChannelStatus {
  side: "left" | "right";
  device_index: number;
  healthy: boolean;
  frozen?: boolean;
  simulation: boolean;
  sim_scene: string | null;
  fps: number;
  frame_age_ms: number | null;
  frame_seq: number;
  resolution: string;
  last_error: string | null;
}

export interface DualCamerasStatus {
  healthy: boolean;
  all_healthy: boolean;
  simulation: boolean;
  fps: number;
  frame_age_ms: number | null;
  resolution: string;
  last_error: string | null;
  left: DualCameraChannelStatus;
  right: DualCameraChannelStatus;
}

export type V3DetectionState =
  | "HEALTHY"
  | "DISEASE_DETECTED"
  | "UNCERTAIN"
  | "NO_MAIZE_LEAF"
  | "CAMERA_OFFLINE"
  | "MODEL_ERROR";

export interface ImageQualityStatus {
  quality_ok: boolean;
  blur_score: number;
  brightness: number;
  contrast: number;
  foliage_ratio: number;
  reason?: string | null;
}

export interface LeafDetection {
  leaf_index: number;
  track_id?: string;
  camera_side?: string;
  bbox: number[];
  normalized_bbox: number[];
  area_ratio?: number;
  foliage_ratio?: number;
  blur_score?: number;
  brightness?: number;
  quality_ok?: boolean;
  is_fallback_full_frame?: boolean;
  status: string;
  v3_state: V3DetectionState;
  condition?: string | null;
  category?: string | null;
  confidence: number;
  maize_leaf_score?: number | null;
  top_predictions?: { condition: string; category?: string; confidence: number }[];
  latency_ms?: number | null;
  reason?: string | null;
}

export interface SideDetectionStatus {
  camera_side: "left" | "right";
  camera_healthy: boolean;
  status: "healthy" | "diseased" | "uncertain" | "no_maize_leaf" | "camera_offline";
  v3_state?: V3DetectionState;
  raw_status: string;
  condition: string | null;
  category?: string | null;
  confidence: number;
  maize_leaf_score: number | null;
  top_predictions: { condition: string; category?: string; confidence: number }[];
  leaf_count?: number;
  leaves?: LeafDetection[];
  quality?: ImageQualityStatus | null;
  model_variant?: string | null;
  localization_method?: string;
  latency_ms: number | null;
  timestamp: string | null;
  consecutive_disease_frames: number;
  stable_disease_confirmed: boolean;
  episode_id?: number;
  episode_active?: boolean;
  inspection_id: number | null;
  image_path: string | null;
  reason: string | null;
}

export interface DualDetectionStatus {
  left: SideDetectionStatus;
  right: SideDetectionStatus;
  confidence_threshold: number;
  stability_frames_required: number;
  model_loaded: boolean;
  model_name: string;
  model_variant?: string;
  localization_method?: string;
}

export interface SidePumpStatus {
  side: "left" | "right";
  active: boolean;
  led_on: boolean;
  duration_sec: number;
  remaining_sec: number;
  cooldown_remaining_sec: number;
  last_spray_iso: string | null;
  last_inspection_id: number | null;
  last_sprayed_episode_id?: number | null;
  last_condition: string | null;
  trigger_count: number;
}

export interface DualSprayStatus {
  auto_mode_enabled: boolean;
  decision: SprayDecision;
  decision_reason: string;
  pulse_duration_sec: number;
  cooldown_sec: number;
  max_duration_sec: number;
  simulation: boolean;
  any_active: boolean;
  last_event_summary: string | null;
  left: SidePumpStatus;
  right: SidePumpStatus;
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
  v3_state?: V3DetectionState;
  condition?: string | null;
  category?: string | null;
  confidence?: number;
  maize_leaf_score?: number;
  latency_ms?: number;
  model_variant?: string;
  localization_method?: string;
  leaf_count?: number;
  leaves?: LeafDetection[];
  quality?: ImageQualityStatus;
  image_path?: string | null;
  timestamp?: string;
  reason?: string;
  top_predictions?: { condition: string; category?: string; confidence: number }[];
  simulation?: boolean;
  source?: string;
  camera_side?: string;
}

export interface RouteStep {
  direction:
    | "forward"
    | "backward"
    | "left"
    | "right"
    | "rotate_left"
    | "rotate_right"
    | "stop";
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
  latency_ms?: number | null;
  simulation?: number | null;
  source?: string;
  camera_side?: string;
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
  simulation?: number | null;
}

export interface EventLogRecord {
  id: number;
  timestamp: string;
  level: string;
  source: string;
  message: string;
  simulation?: number | null;
}

export interface BotStateSnapshot {
  app: string;
  simulation_mode: boolean;
  mode: OperatingMode;
  vision_active: boolean;
  operator: { active: boolean; timeout_sec: number };
  spray: {
    active: boolean;
    legacy_active?: boolean;
    simulation: boolean;
    physical_output_enabled: boolean;
  };
  dual_spray?: DualSprayStatus;
  vision: VisionState;
  esp32: ArduinoState;
  arduino?: ArduinoState;
  safety: {
    estop_latched: boolean;
    estop_reason: string | null;
    max_motor_speed: number;
    pump_max_duration_sec: number;
    allow_move_while_spraying?: boolean;
  };
  camera: DualCamerasStatus;
  cameras?: DualCamerasStatus;
  dual_detection?: DualDetectionStatus;
  route: {
    running: boolean;
    paused: boolean;
    route_name: string | null;
    current_step_index: number;
    total_steps: number;
    step_remaining_sec: number;
  };
  ai: {
    model_loaded: boolean;
    model_name: string;
    model_variant?: string;
    model_load_ms?: number;
    localization_method?: string;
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
