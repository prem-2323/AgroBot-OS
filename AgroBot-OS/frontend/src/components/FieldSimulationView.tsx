import { useEffect, useRef, useState } from "react";
import { Compass, Eye, Layers, Maximize2, Minimize2 } from "lucide-react";
import { BotStateSnapshot } from "../types";
import { Badge } from "../ui";

interface Props {
  state: BotStateSnapshot;
  overlay?: boolean;
  large?: boolean;
  allowFullscreen?: boolean;
  onFallback?: () => void;
}

export function FieldSimulationView({
  state,
  overlay = false,
  large = false,
  allowFullscreen = false,
  onFallback,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [topDown, setTopDown] = useState(true);
  const [fullscreen, setFullscreen] = useState(false);
  const stateRef = useRef(state);
  stateRef.current = state;
  const overlayRef = useRef(overlay);
  overlayRef.current = overlay;
  const topDownRef = useRef(topDown);
  topDownRef.current = topDown;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    let lastTime = performance.now();
    let travel = 0;
    let heading = 0;
    let lateral = 0;

    const render = (now: number) => {
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;

      const s = stateRef.current;
      const w = canvas.width;
      const h = canvas.height;
      const horizonY = Math.round(h * 0.34);

      const left = s.esp32.connected ? s.esp32.left_speed : 0;
      const right = s.esp32.connected ? s.esp32.right_speed : 0;
      const avgSpeed = (left + right) / 2;
      const turnRate = (left - right) / 100;

      // Deterministic motion integration
      travel = (travel + avgSpeed * dt * 0.045) % 1;
      if (travel < 0) travel += 1;
      heading = Math.max(-0.35, Math.min(0.35, heading * 0.92 + turnRate * dt * 1.4));
      lateral = Math.max(-0.35, Math.min(0.35, lateral * 0.95 + turnRate * dt * 0.5));

      const vpX = w * 0.5 - heading * w * 0.28;

      // 1. Sky & distant field horizon
      const sky = ctx.createLinearGradient(0, 0, 0, horizonY);
      sky.addColorStop(0, "#1e3a5f");
      sky.addColorStop(0.6, "#6ea1c4");
      sky.addColorStop(1, "#bdd7e7");
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, w, horizonY);

      // Distant treeline silhouette
      ctx.fillStyle = "#2b4a38";
      ctx.beginPath();
      ctx.moveTo(0, horizonY);
      for (let x = 0; x <= w; x += 24) {
        const ridge = Math.sin(x * 0.03) * 5 + Math.cos(x * 0.07) * 3;
        ctx.lineTo(x, horizonY - 8 - Math.abs(ridge));
      }
      ctx.lineTo(w, horizonY);
      ctx.closePath();
      ctx.fill();

      // 2. Agricultural soil bed
      const soil = ctx.createLinearGradient(0, horizonY, 0, h);
      soil.addColorStop(0, "#4a3728");
      soil.addColorStop(0.5, "#3b2a1e");
      soil.addColorStop(1, "#2a1d14");
      ctx.fillStyle = soil;
      ctx.fillRect(0, horizonY, w, h - horizonY);

      // Furrow guidelines & soil texture
      ctx.strokeStyle = "rgba(92, 68, 48, 0.55)";
      ctx.lineWidth = 1.5;
      for (const offset of [-0.45, -0.22, 0, 0.22, 0.45]) {
        ctx.beginPath();
        ctx.moveTo(vpX + offset * 18, horizonY);
        ctx.lineTo(w * 0.5 + (offset - lateral) * w * 1.15, h);
        ctx.stroke();
      }

      // Deterministic soil clods moving with perspective
      ctx.fillStyle = "rgba(120, 90, 66, 0.45)";
      for (let i = 0; i < 28; i++) {
        const z = ((i / 28 + travel) % 1);
        const depth = Math.pow(z, 1.85);
        const y = horizonY + depth * (h - horizonY);
        const spread = 0.08 + depth * 0.46;
        const lane = ((i * 73) % 100) / 100 - 0.5;
        const x = vpX + (lane - lateral * depth) * w * spread * 1.6;
        const r = 1 + depth * 2.8;
        ctx.fillRect(x, y, r * 1.6, r);
      }

      // 3. Maize crop rows (left & right in perspective)
      const plantsPerRow = 11;
      for (let i = 0; i < plantsPerRow; i++) {
        const z = (i / plantsPerRow + travel) % 1;
        const depth = Math.pow(z, 2.0);
        if (depth < 0.02) continue;

        const y = horizonY + depth * (h - horizonY) * 1.05;
        const scale = 0.14 + depth * 1.05;
        const rowHalf = 0.16 + depth * 0.44;

        for (const side of [-1, 1]) {
          const x =
            vpX +
            side * rowHalf * w * 0.72 -
            lateral * depth * w * 0.35;

          const stalkH = 88 * scale;
          // Shadow
          ctx.fillStyle = "rgba(15, 10, 6, 0.28)";
          ctx.beginPath();
          ctx.ellipse(x, y + 2, 18 * scale, 5 * scale, 0, 0, Math.PI * 2);
          ctx.fill();

          // Maize stalk
          ctx.strokeStyle = "#3f7d3a";
          ctx.lineWidth = Math.max(1.5, 4 * scale);
          ctx.beginPath();
          ctx.moveTo(x, y);
          ctx.lineTo(x + side * 3 * scale, y - stalkH);
          ctx.stroke();

          // Layered maize leaves
          const leafColors = ["#2e6f34", "#3b8c42", "#4aa64d"];
          for (let l = 0; l < 4; l++) {
            const ly = y - stalkH * (0.25 + l * 0.2);
            const lw = (28 - l * 3) * scale;
            const lh = 10 * scale;
            ctx.fillStyle = leafColors[l % leafColors.length];
            ctx.beginPath();
            ctx.moveTo(x, ly);
            ctx.quadraticCurveTo(
              x - lw * 0.7,
              ly - lh,
              x - lw,
              ly + lh * 0.4,
            );
            ctx.quadraticCurveTo(x - lw * 0.4, ly + lh * 0.1, x, ly + 2);
            ctx.fill();

            ctx.beginPath();
            ctx.moveTo(x, ly);
            ctx.quadraticCurveTo(
              x + lw * 0.7,
              ly - lh,
              x + lw,
              ly + lh * 0.4,
            );
            ctx.quadraticCurveTo(x + lw * 0.4, ly + lh * 0.1, x, ly + 2);
            ctx.fill();
          }

          // Tassel on top
          ctx.strokeStyle = "#c9b36b";
          ctx.lineWidth = Math.max(1, 1.8 * scale);
          ctx.beginPath();
          ctx.moveTo(x + side * 3 * scale, y - stalkH);
          ctx.lineTo(x + side * 7 * scale, y - stalkH - 12 * scale);
          ctx.stroke();
        }
      }

      // 4. Night / Rover LED headlamp illumination
      if (s.esp32.light_on) {
        const beam = ctx.createRadialGradient(
          w * 0.5,
          h,
          10,
          w * 0.5,
          h * 0.65,
          w * 0.55,
        );
        beam.addColorStop(0, "rgba(253, 230, 138, 0.26)");
        beam.addColorStop(1, "rgba(253, 230, 138, 0)");
        ctx.fillStyle = beam;
        ctx.fillRect(0, horizonY, w, h - horizonY);
      }

      // 5. Crop-row navigation overlay
      const showOverlay =
        overlayRef.current || s.vision_active || s.mode === "vision";
      if (showOverlay) {
        // Row corridor guides
        ctx.strokeStyle = "rgba(52, 211, 153, 0.8)";
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.beginPath();
        ctx.moveTo(vpX - 16, horizonY + 8);
        ctx.lineTo(w * 0.24 - lateral * w * 0.3, h);
        ctx.moveTo(vpX + 16, horizonY + 8);
        ctx.lineTo(w * 0.76 - lateral * w * 0.3, h);
        ctx.stroke();
        ctx.setLineDash([]);

        // Centerline & steering vector
        const steer = s.vision.steering_error || 0;
        const targetX = w * 0.5 + steer * w * 0.25;
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(w * 0.5, h - 12);
        ctx.lineTo(targetX, horizonY + 34);
        ctx.stroke();

        ctx.fillStyle = "rgba(11, 18, 32, 0.78)";
        ctx.fillRect(12, h - 56, 210, 26);
        ctx.fillStyle = "#34d399";
        ctx.font = "600 11px Inter, sans-serif";
        ctx.fillText(
          `ROW NAV: ${s.vision.recommended_action.toUpperCase()} (${(steer * 100).toFixed(0)}%)`,
          20,
          h - 39,
        );
      }

      // 6. Simulated water spray cone
      if (s.spray.active || s.esp32.pump_on) {
        const pulse = (now * 0.006) % 1;
        for (const nozzleX of [w * 0.38, w * 0.62]) {
          const cone = ctx.createRadialGradient(
            nozzleX,
            h - 10,
            4,
            nozzleX,
            h - 68,
            64,
          );
          cone.addColorStop(0, "rgba(56, 189, 248, 0.55)");
          cone.addColorStop(1, "rgba(56, 189, 248, 0)");
          ctx.fillStyle = cone;
          ctx.beginPath();
          ctx.moveTo(nozzleX, h - 8);
          ctx.lineTo(nozzleX - 42, h - 90);
          ctx.lineTo(nozzleX + 42, h - 90);
          ctx.closePath();
          ctx.fill();

          ctx.fillStyle = "rgba(186, 230, 253, 0.8)";
          for (let d = 0; d < 8; d++) {
            const frac = (d / 8 + pulse) % 1;
            const dx = nozzleX + Math.sin(d * 2.1) * 28 * frac;
            const dy = h - 14 - frac * 72;
            ctx.beginPath();
            ctx.arc(dx, dy, 1.8, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }

      // 7. Optional top-down rover minimap
      if (topDownRef.current) {
        const mw = 112;
        const mh = 112;
        const mx = w - mw - 12;
        const my = 44;

        ctx.fillStyle = "rgba(11, 18, 32, 0.84)";
        ctx.strokeStyle = "rgba(52, 211, 153, 0.4)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(mx, my, mw, mh, 10);
        ctx.fill();
        ctx.stroke();

        // Top-down crop rows
        ctx.fillStyle = "#2e6f34";
        for (let r = 0; r < 5; r++) {
          const ry = my + 12 + ((r * 22 + travel * 22) % 92);
          ctx.beginPath();
          ctx.arc(mx + 20, ry, 5, 0, Math.PI * 2);
          ctx.arc(mx + mw - 20, ry, 5, 0, Math.PI * 2);
          ctx.fill();
        }

        // Rover body
        ctx.save();
        ctx.translate(mx + mw * 0.5 - lateral * 22, my + mh * 0.58);
        ctx.rotate(heading * 0.9);
        ctx.fillStyle = s.safety.estop_latched ? "#f87171" : "#34d399";
        ctx.fillRect(-12, -16, 24, 32);
        ctx.fillStyle = "#0b1220";
        ctx.fillRect(-8, -11, 16, 22);
        // 4 wheels
        ctx.fillStyle = "#cbd5e1";
        ctx.fillRect(-16, -14, 4, 10);
        ctx.fillRect(12, -14, 4, 10);
        ctx.fillRect(-16, 4, 4, 10);
        ctx.fillRect(12, 4, 4, 10);
        // Heading arrow
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(0, -16);
        ctx.lineTo(0, -25);
        ctx.stroke();
        ctx.restore();

        ctx.fillStyle = "#98acc1";
        ctx.font = "600 9px Inter, sans-serif";
        ctx.fillText("TOP-DOWN SIM", mx + 22, my + mh - 6);
      }

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animId);
  }, []);

  return (
    <div>
      <div
        className={
          "camera " +
          (large ? "large " : "") +
          (fullscreen ? "fullscreen-cam" : "")
        }
      >
        <canvas
          ref={canvasRef}
          width={640}
          height={360}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
        <div className="camera-label">
          <Badge tone={state.camera.healthy ? "good" : "danger"}>
            {state.camera.healthy ? "CAM 01" : "OFFLINE"}
          </Badge>
          <span>SIMULATED FIELD · GENERATED VISUAL</span>
          {(state.spray.active || state.esp32.pump_on) && (
            <Badge tone="warn">SIMULATED SPRAY</Badge>
          )}
        </div>
        <div className="camera-footer">
          <span>
            L:{state.esp32.left_speed}% · R:{state.esp32.right_speed}%
          </span>
          <span>Deterministic Canvas · {state.camera.resolution}</span>
        </div>
      </div>
      <div className="sim-toolbar">
        <div className="inline-actions">
          <button
            type="button"
            className="button ghost"
            onClick={() => setTopDown((v) => !v)}
          >
            <Compass size={14} /> {topDown ? "Hide top-down" : "Show top-down"}
          </button>
          {onFallback && (
            <button type="button" className="button ghost" onClick={onFallback}>
              <Layers size={14} /> Backend stream
            </button>
          )}
        </div>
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
        {!allowFullscreen && (
          <small style={{ display: "flex", alignItems: "center", gap: 4 }}>
            <Eye size={13} /> Visual simulation only (not field-validated)
          </small>
        )}
      </div>
    </div>
  );
}
