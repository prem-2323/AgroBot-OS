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
    title: "OpenCV Camera Pipeline",
    layer: "Vision & Row Guidance",
    status: "software",
    statusLabel: "Software Tested (Sim)",
    summary:
      "Captures frames from USB webcam (or simulation generator), computes experimental crop-row steering error, and feeds leaf snapshots.",
    interfaceInfo: "OpenCV MJPEG stream + vision-overlay endpoints",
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
    title: "USB Serial Communication",
    layer: "Compute-to-MCU Link",
    status: "software",
    statusLabel: "Protocol Tested (Mock)",
    summary:
      "115200 baud framed serial protocol carrying signed motor PWM, relay states, heartbeats, and sequence acknowledgements.",
    interfaceInfo: "UART / USB-CDC 115200 bps · 1.2s watchdog timeout",
    icon: Usb,
  },
  {
    id: "esp32",
    title: "ESP32 Controller",
    layer: "Real-Time Safety MCU",
    status: "pending",
    statusLabel: "Compiled · Bench Pending",
    summary:
      "Owns hardware PWM, relay outputs, independent communication watchdog, and latched emergency stop.",
    interfaceInfo: "Arduino/ESP32 firmware (firmware/esp32/esp32.ino)",
    icon: Cpu,
  },
  {
    id: "driver",
    title: "Motor Driver",
    layer: "Power Electronics",
    status: "pending",
    statusLabel: "Pending Physical Validation",
    summary:
      "Dual H-bridge stage converting ESP32 PWM + direction signals into differential left/right drive power.",
    interfaceInfo: "Hardware current & thermal margin validation pending",
    icon: Zap,
  },
  {
    id: "motors",
    title: "Four Motors",
    layer: "Rover Mobility",
    status: "pending",
    statusLabel: "Pending Physical Validation",
    summary:
      "Four-wheel differential skid-steer drivetrain (paired left/right channels) for inter-row crop navigation.",
    interfaceInfo: "Wheels-lifted polarity & stall current test pending",
    icon: Gauge,
  },
  {
    id: "pump",
    title: "Relay and Water Pump",
    layer: "Targeted Demonstration",
    status: "pending",
    statusLabel: "Pending Physical Validation",
    summary:
      "4-channel opto-isolated relay driving a water-only pump, bounded by software duration limits and hardware watchdog.",
    interfaceInfo: "Max 4.0s bounded pulse · water-only demonstration",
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
