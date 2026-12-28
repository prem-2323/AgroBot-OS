import { ImageQualityStatus, LeafDetection, V3DetectionState } from "../types";
import { Badge, human, pct } from "../ui";

const BOX_COLORS: Record<V3DetectionState, string> = {
  HEALTHY: "#10b981",
  DISEASE_DETECTED: "#ef4444",
  UNCERTAIN: "#f59e0b",
  NO_MAIZE_LEAF: "#64748b",
  CAMERA_OFFLINE: "#ef4444",
  MODEL_ERROR: "#ef4444",
};

export function v3BadgeInfo(
  v3State: V3DetectionState | undefined,
  cameraHealthy = true,
  rawStatus?: string,
): { text: string; tone: "good" | "warn" | "danger" | "neutral" } {
  if (!cameraHealthy || v3State === "CAMERA_OFFLINE") {
    return { text: "CAMERA OFFLINE", tone: "danger" };
  }
  if (rawStatus === "awaiting_scan") {
    return { text: "AWAITING SCAN", tone: "neutral" };
  }
  switch (v3State) {
    case "HEALTHY":
      return { text: "HEALTHY", tone: "good" };
    case "DISEASE_DETECTED":
      return { text: "DISEASE DETECTED", tone: "danger" };
    case "NO_MAIZE_LEAF":
      return { text: "NO MAIZE LEAF", tone: "neutral" };
    case "MODEL_ERROR":
      return { text: "MODEL ERROR", tone: "danger" };
    default:
      return { text: "UNCERTAIN", tone: "warn" };
  }
}

export function QualityBadge({
  quality,
}: {
  quality: ImageQualityStatus | null | undefined;
}) {
  if (!quality) return null;
  if (quality.quality_ok) {
    return (
      <Badge tone="good">
        Quality OK · Blur {quality.blur_score} · Light {quality.brightness}
      </Badge>
    );
  }
  return (
    <Badge tone="warn">
      Quality Warning ({human(quality.reason || "low_quality")})
    </Badge>
  );
}

/**
 * Renders genuine Stage A prototype foliage ROI bounding boxes in normalized coordinates.
 * Never fabricates boxes when localization returned empty or fell back to uncropped close-up.
 */
export function LeafOverlay({
  leaves,
}: {
  leaves: LeafDetection[] | undefined;
}) {
  const realBoxes = (leaves || []).filter(
    (l) =>
      Array.isArray(l.normalized_bbox) &&
      l.normalized_bbox.length === 4 &&
      !l.is_fallback_full_frame &&
      l.v3_state !== "NO_MAIZE_LEAF",
  );
  if (!realBoxes.length) return null;

  return (
    <svg
      viewBox="0 0 1000 1000"
      preserveAspectRatio="none"
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
      }}
    >
      {realBoxes.map((leaf) => {
        const [nx1, ny1, nx2, ny2] = leaf.normalized_bbox;
        const x = nx1 * 1000;
        const y = ny1 * 1000;
        const w = Math.max(10, (nx2 - nx1) * 1000);
        const h = Math.max(10, (ny2 - ny1) * 1000);
        const color = BOX_COLORS[leaf.v3_state] || "#f59e0b";
        const tag = `${leaf.track_id || "#" + leaf.leaf_index} · ${
          leaf.condition ? human(leaf.condition) : leaf.v3_state
        } ${pct(leaf.confidence)}`;
        const labelY = y > 56 ? y - 48 : y + 4;
        return (
          <g key={`${leaf.leaf_index}-${leaf.track_id || ""}`}>
            <rect
              x={x}
              y={y}
              width={w}
              height={h}
              fill="none"
              stroke={color}
              strokeWidth={6}
              rx={8}
            />
            <rect
              x={x}
              y={labelY}
              width={Math.min(980 - x, Math.max(220, tag.length * 14))}
              height={42}
              fill="rgba(9, 17, 29, 0.86)"
              stroke={color}
              strokeWidth={2}
              rx={6}
            />
            <text
              x={x + 12}
              y={labelY + 28}
              fill="#f1f5f9"
              fontSize={24}
              fontWeight={700}
              fontFamily="system-ui, sans-serif"
            >
              {tag}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
