import { useState } from "react";
import {
  BrainCircuit,
  Camera,
  Cpu,
  Database,
  Droplets,
  Gauge,
  Globe,
  HardDrive,
  Server,
  Usb,
  Zap,
} from "lucide-react";
import { Badge } from "../ui";

interface ArchNode {
  id: string;
  title: string;
  layer: string;
  status: "software" | "pending";
  statusLabel: string;
  summary: string;
  interfaceInfo: string;
  icon: typeof Cpu;
}

const NODES: ArchNode[] = [
  {
    id: "react",
    title: "React Dashboard",
    layer: "Operator UI",
    status: "software",
    statusLabel: "Implemented & Tested",
    summary:
      "12-page TypeScript + Vite SPA with live WebSocket telemetry, operator lease heartbeat, keyboard/joystick drive, and offline presentation mode.",
    interfaceInfo: "HTTP REST + WebSocket (/ws/telemetry) on localhost:8000",
    icon: Globe,
  },
  {
    id: "fastapi",
    title: "FastAPI Backend",
    layer: "Edge Control Server",
    status: "software",
    statusLabel: "Implemented & Tested",
    summary:
      "Coordinates operator leases, motion priority queue, route execution, AI patrol, safety interlocks, and static frontend serving.",
    interfaceInfo: "Python 3.11 + Uvicorn + Pydantic · 15 pytest checks passing",
    icon: Server,
  },
  {
    id: "pi5",
    title: "Raspberry Pi 5",
    layer: "Edge Compute Host",
    status: "pending",
    statusLabel: "Pending Field Bench",
    summary:
      "8GB single-board Linux host running FastAPI, OpenCV, ONNX Runtime, and SQLite locally without cloud dependency.",
    interfaceInfo: "Linux systemd service (deployment/agrobot.service)",
    icon: HardDrive,
  },
  {
    id: "opencv",
    title: "Dual USB Cameras",
    layer: "Left & Right Vision",
    status: "software",
    statusLabel: "Software Tested (Sim)",
    summary:
      "Two independent OpenCV camera pipelines (Left Index 0, Right Index 1) capturing crop rows and maize leaf snapshots independently.",
    interfaceInfo: "GET /api/cameras/left/stream & /api/cameras/right/stream",
    icon: Camera,
  },
  {
    id: "onnx",
    title: "ONNX Runtime",
    layer: "On-Device AI",
    status: "software",
    statusLabel: "Implemented & Benchmarked",
    summary:
      "Runs quantized INT8 dual-head MobileNetV2 (8 maize conditions + maize presence rejection + 65% uncertainty gate).",
    interfaceInfo: "maize_leaf_int8.onnx (2.75 MB) · 91.67% held-out accuracy",
    icon: BrainCircuit,
  },
  {
    id: "sqlite",
    title: "SQLite Database",
    layer: "Local Persistence",
    status: "software",
    statusLabel: "Implemented & Tested",
    summary:
      "Stores crop inspections, saved routes, mission logs, and safety events with simulation/hardware provenance.",
    interfaceInfo: "AgroBot-OS/data/agrobot.db · CSV export",
    icon: Database,
  },
  {
    id: "usb",
    title: "USB Serial (115200)",
    layer: "Pi-to-Arduino Link",
    status: "software",
    statusLabel: "Protocol Tested (Mock)",
    summary:
      "115200 baud framed USB serial carrying MOVE, PUMP_LEFT, PUMP_RIGHT, PUMP_SIDE, LIGHT_LEFT, LIGHT_RIGHT, HEARTBEAT (100ms), and ESTOP.",
    interfaceInfo: "USB Serial /dev/ttyACM0 · 500ms watchdog timeout",
    icon: Usb,
  },
  {
    id: "esp32",
    title: "Arduino Uno Controller",
    layer: "Real-Time Safety MCU",
    status: "pending",
    statusLabel: "Firmware Ready · Bench Pending",
    summary:
      "Owns 2x L298N drivers (D5-D10 wheels, A0-A5 pumps), Left/Right LEDs (D11-D12), independent watchdog, and latched emergency stop.",
    interfaceInfo: "firmware/arduino_uno/agrobot_uno.ino",
    icon: Cpu,
  },
  {
    id: "driver",
    title: "2 × L298N Drivers",
    layer: "Power Electronics",
    status: "pending",
    statusLabel: "Pending Physical Validation",
    summary:
      "Wheel L298N (D5-D10) for 4 DC gear motors and Pump L298N (A0-A5) for independent Left & Right spray pumps.",
    interfaceInfo: "Hardware current & thermal margin validation pending",
    icon: Zap,
  },
  {
    id: "motors",
    title: "Four DC Gear Motors",
    layer: "Rover Mobility",
    status: "pending",
    statusLabel: "Pending Physical Validation",
    summary:
      "Four-wheel differential drive (2 motors left, 2 motors right) capable of moving simultaneously while targeted spraying operates.",
    interfaceInfo: "Wheels-lifted polarity & stall current test pending",
    icon: Gauge,
  },
  {
    id: "pump",
    title: "Dual Pumps & LEDs",
    layer: "Targeted Spot Spraying",
    status: "pending",
    statusLabel: "Pending Physical Validation",
    summary:
      "2 independent water spray pumps (Pump L298N A0-A5) and Left/Right LEDs (D11/D12) driven by LEFT/RIGHT/BOTH decision engine.",
    interfaceInfo: "Max 4.0s bounded pulse · cooldown & camera-loss shutoff",
    icon: Droplets,
  },
];

export function ArchitectureDiagram() {
  const [selectedId, setSelectedId] = useState<string>("fastapi");
  const selected = NODES.find((n) => n.id === selectedId) || NODES[0];

  return (
    <div className="stack">
      <div className="inline-actions" style={{ justifyContent: "space-between" }}>
        <small>Click any component to inspect its interface and validation status.</small>
        <div className="inline-actions">
          <Badge tone="good">Implemented software</Badge>
          <Badge tone="warn">Pending physical validation</Badge>
        </div>
      </div>
      <div className="arch-grid">
        {NODES.map((node) => {
          const Icon = node.icon;
          const active = node.id === selected.id;
          return (
            <button
              key={node.id}
              type="button"
              className={"arch-node-btn " + (active ? "selected" : "")}
              onClick={() => setSelectedId(node.id)}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  width: "100%",
                }}
              >
                <Icon size={18} color="var(--accent)" />
                <Badge tone={node.status === "software" ? "good" : "warn"}>
                  {node.status === "software" ? "Software" : "Hardware"}
                </Badge>
              </div>
              <strong style={{ fontSize: 13 }}>{node.title}</strong>
              <small>{node.layer}</small>
            </button>
          );
        })}
      </div>
      <div
        style={{
          padding: 14,
          borderRadius: 10,
          background: "var(--surface2)",
          border: "1px solid var(--border)",
        }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
            marginBottom: 6,
          }}
        >
          <strong style={{ fontSize: 15 }}>
            {selected.title} · <span style={{ color: "var(--muted)" }}>{selected.layer}</span>
          </strong>
          <Badge tone={selected.status === "software" ? "good" : "warn"}>
            {selected.statusLabel}
          </Badge>
        </div>
        <p style={{ fontSize: 13, marginBottom: 6 }}>{selected.summary}</p>
        <small>Interface: {selected.interfaceInfo}</small>
      </div>
    </div>
  );
}
