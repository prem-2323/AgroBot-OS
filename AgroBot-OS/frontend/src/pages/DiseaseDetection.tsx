import { useRef, useState } from "react";
import {
  Camera as CameraIcon,
  Download,
  FileImage,
  Leaf,
  Printer,
  UploadCloud,
} from "lucide-react";
import { api, assetUrl } from "../services/api";
import { LeafOverlay, QualityBadge, v3BadgeInfo } from "../components/LeafOverlay";
import { BotStateSnapshot, DiseaseResult, InspectionRecord } from "../types";
import {
  Action,
  Badge,
  Camera,
  Card,
  date,
  Empty,
  human,
  Loading,
  Notice,
  Notify,
  pct,
  ResultStatus,
  SectionTitle,
  useData,
} from "../ui";

const GUIDANCE: Record<string, string> = {
  Common_Rust:
    "Inspect lower and mid-canopy leaves for cinnamon-brown pustules; consult local agronomy guidelines if spread is above threshold.",
  Fall_Armyworm:
    "Check whorl and young leaves for larval feeding; scout adjacent plants and follow integrated pest management (IPM) guidance.",
  Grasshopper:
    "Monitor field margins for chewing defoliation; assess overall canopy loss before considering intervention.",
  Healthy:
    "No visible foliar disease or pest signature detected in this close-up. Continue routine scouting.",
  Leaf_Beetle:
    "Inspect leaf surfaces for linear feeding scars and adult beetles; evaluate population density across multiple rows.",
  Leaf_Blight:
    "Look for elongated tan-to-gray lesions; note field humidity and review resistant hybrid or fungicide timing recommendations.",
  Leaf_Spot:
    "Check for small circular/rectangular necrotic spots; track progression across upper leaves.",
  Maize_Streak_Virus:
    "Observe chlorotic streaking along leaf veins and check for leafhopper vectors; remove severely stunted seedlings if advised.",
};

export function InspectionTable({ rows }: { rows: InspectionRecord[] }) {
  if (!rows.length)
    return (
      <Empty
        text="No inspections yet"
        detail="Scan a leaf or upload a photograph to create records."
      />
    );
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Time</th>
            <th>Result</th>
            <th>Confidence</th>
            <th>Latency</th>
            <th>Source</th>
            <th>Environment</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{date(r.timestamp)}</td>
              <td>
                {r.condition ? (
                  human(r.condition)
                ) : (
                  <ResultStatus status={r.status} />
                )}
              </td>
              <td>{pct(r.confidence)}</td>
              <td>{r.latency_ms == null ? "—" : r.latency_ms + " ms"}</td>
              <td>{human(r.source)}</td>
              <td>
                {r.simulation == null
                  ? "Legacy"
                  : r.simulation
                    ? "Simulation"
                    : "Hardware"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function DiseaseDetection({
  state,
  notify,
  ready,
}: {
  state: BotStateSnapshot;
  notify: Notify;
  ready: boolean;
}) {
  const [result, setResult] = useState<DiseaseResult | null>(
      state.ai.last_result,
    ),
    [busy, setBusy] = useState(false),
    [dragOver, setDragOver] = useState(false),
    [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const records = useData(api.getDiseaseHistory, 3000);
  const samples = useData(api.getModels);
  const [sample, setSample] = useState("");
  const inspect = async (file?: File) => {
    setBusy(true);
    if (file) {
      const obj = URL.createObjectURL(file);
      setPreviewUrl((prev) => {
        if (prev && prev.startsWith("blob:")) URL.revokeObjectURL(prev);
        return obj;
      });
    }
    try {
      const prediction = file
        ? await api.inspectUpload(file)
        : await api.inspectLive();
      setResult(prediction);
      await records.refresh();
      notify("Inspection recorded");
    } catch (e) {
      notify(e instanceof Error ? e.message : "Inspection failed", "error");
    } finally {
      setBusy(false);
    }
  };
  const shown = result || state.ai.last_result;
  const top3 = shown?.top_predictions?.slice(0, 3) || [];
  const isAccepted =
    shown?.status === "maize_leaf" || shown?.status === "accepted";
  const guidance =
    isAccepted && shown?.condition
      ? GUIDANCE[shown.condition] ||
        "Review with an agronomist before taking field action."
      : shown?.v3_state === "UNCERTAIN" || shown?.status === "uncertain"
        ? "Confidence or image quality is below threshold. Ensure good lighting, sharp focus, and a clear view of a maize leaf."
        : shown?.v3_state === "NO_MAIZE_LEAF" ||
            shown?.status === "no_maize_leaf" ||
            shown?.status === "non_maize"
          ? "Stage A/B rejected this frame as soil, indoor clutter, or a non-maize object."
          : null;
  return (
    <>
      <SectionTitle
        title="AI Crop Scanner"
        description="Classify a close-up maize leaf using the on-device dual-head ONNX model."
        actions={
          <>
            <button
              type="button"
              className="button secondary no-print"
              disabled={!shown}
              onClick={() => window.print()}
            >
              <Printer size={15} /> Print report
            </button>
            <a
              className="button secondary"
              href={assetUrl("/api/reports/export.csv")}
            >
              <Download size={15} /> Export records
            </a>
          </>
        }
      />
      <Notice>
        Use a close-up leaf photograph. Uncertain and non-maize images are
        reported separately. Predictions are screening results and require field
        confirmation.
      </Notice>
      <div className="grid main-grid">
        <Card
          title="Capture station"
          subtitle={
            state.simulation_mode
              ? "Generated camera view · uploaded images use real inference"
              : "USB camera · snapshot inspection"
          }
        >
          <Camera state={state} large />
          <div
            className={"dropzone mt " + (dragOver ? "active" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const file = e.dataTransfer.files?.[0];
              if (file && !busy && state.ai.model_loaded) void inspect(file);
            }}
            onClick={() => fileInputRef.current?.click()}
          >
            <UploadCloud size={20} color="var(--accent)" />
            <div style={{ marginTop: 4, fontWeight: 600 }}>
              Drag &amp; drop a leaf image here, or click to browse
            </div>
            <small>Supports JPG / PNG close-up maize leaf photographs</small>
          </div>
          <div className="inline-actions mt">
            <button
              className="button primary"
              disabled={busy || !state.camera.healthy || !state.ai.model_loaded}
              onClick={() => inspect()}
            >
              <CameraIcon size={16} />
              {busy ? "Analyzing…" : "Capture & classify"}
            </button>
            <label className="button secondary">
              <FileImage size={16} /> Upload image
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                disabled={busy || !state.ai.model_loaded}
                style={{ display: "none" }}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) void inspect(file);
                  e.target.value = "";
                }}
              />
            </label>
            {state.simulation_mode && state.mode !== "ai" && (
              <Action
                variant="secondary"
                disabled={!ready}
                notify={notify}
                onClick={() => api.setMode("ai")}
              >
                Show simulated leaf view
              </Action>
            )}
          </div>
          <div className="fields mt">
            <label className="field">
              Held-out dataset example
              <select
                value={sample}
                onChange={(e) => {
                  setSample(e.target.value);
                  if (e.target.value) setPreviewUrl(assetUrl(e.target.value));
                }}
              >
                <option value="">Choose example</option>
                {samples.data?.dataset.classes.map((c: any) => (
                  <option key={c.name} value={c.image}>
                    {human(c.name)}
                  </option>
                ))}
              </select>
            </label>
            <div style={{ alignSelf: "end" }}>
              <Action
                disabled={!sample || busy || !state.ai.model_loaded}
                notify={notify}
                onClick={async () => {
                  const response = await fetch(assetUrl(sample));
                  if (!response.ok)
                    throw new Error("Dataset example unavailable");
                  await inspect(
                    new File(
                      [await response.blob()],
                      sample.split("/").pop() || "sample.jpg",
                      { type: "image/jpeg" },
                    ),
                  );
                }}
              >
                Analyze example
              </Action>
            </div>
          </div>
          {!state.ai.model_loaded && (
            <Notice danger>AI model is unavailable. See diagnostics.</Notice>
          )}
        </Card>
        <Card
          title="Prediction result"
          action={<Leaf size={20} color="var(--accent)" />}
        >
          {busy ? (
            <div className="stack">
              {previewUrl && (
                <img
                  className="result-image"
                  src={previewUrl}
                  alt="Selected leaf preview"
                />
              )}
              <Loading />
              <small>Running local ONNX Runtime inference…</small>
            </div>
          ) : shown ? (
            <div className="stack">
              {(shown.image_path || previewUrl) && (
                <div style={{ position: "relative", overflow: "hidden", borderRadius: 10 }}>
                  <img
                    className="result-image"
                    style={{ display: "block", width: "100%" }}
                    src={
                      shown.image_path
                        ? assetUrl(shown.image_path)
                        : previewUrl || ""
                    }
                    alt="Inspected image"
                  />
                  <LeafOverlay leaves={shown.leaves} />
                </div>
              )}
              <div>
                <div className="inline-actions">
                  <ResultStatus status={shown.status} />
                  {(() => {
                    const v3b = v3BadgeInfo(shown.v3_state, true);
                    return <Badge tone={v3b.tone}>{v3b.text}</Badge>;
                  })()}
                  <QualityBadge quality={shown.quality} />
                </div>
                <h2 style={{ fontSize: 24, marginTop: 7 }}>
                  {shown.condition
                    ? `${human(shown.condition)}${shown.category ? ` (${human(shown.category)})` : ""}`
                    : human(shown.v3_state || shown.status)}
                </h2>
                {shown.reason && (
                  <p style={{ color: "var(--muted)" }}>{shown.reason}</p>
                )}
              </div>
              <div className="label-value">
                Localized Leaves (Stage A Prototype ROI)
                <strong>{shown.leaf_count ?? shown.leaves?.length ?? 0}</strong>
              </div>
              <div className="label-value">
                Condition confidence<strong>{pct(shown.confidence)}</strong>
              </div>
              <div className="label-value">
                Maize presence score
                <strong>{pct(shown.maize_leaf_score)}</strong>
              </div>
              <div className="label-value">
                Inference latency / Classifier
                <strong>
                  {shown.latency_ms == null ? "—" : shown.latency_ms + " ms"}
                  {shown.model_variant ? ` · ${shown.model_variant.toUpperCase()}` : ""}
                </strong>
              </div>
              {shown.leaves && shown.leaves.length > 0 && (
                <div>
                  <h3 style={{ fontSize: 13, marginBottom: 6 }}>
                    Per-leaf Stage A + B breakdown
                  </h3>
                  {shown.leaves.map((leaf) => (
                    <div
                      key={`${leaf.leaf_index}-${leaf.track_id || ""}`}
                      className="label-value"
                      style={{ fontSize: 12 }}
                    >
                      <span>
                        Leaf #{leaf.leaf_index} [{leaf.bbox.join(", ")}]
                        {leaf.is_fallback_full_frame ? " (full close-up)" : ""}
                      </span>
                      <strong>
                        {leaf.condition ? human(leaf.condition) : leaf.v3_state} ·{" "}
                        {pct(leaf.confidence)}
                      </strong>
                    </div>
                  ))}
                </div>
              )}
              {top3.length ? (
                <div>
                  <h3 style={{ fontSize: 13, marginBottom: 8 }}>
                    Top-3 class probabilities
                  </h3>
                  {top3.map((p) => (
                    <div key={p.condition} style={{ margin: "8px 0" }}>
                      <div className="label-value">
                        {human(p.condition)}
                        <strong>{pct(p.confidence)}</strong>
                      </div>
                      <div className="progress">
                        <i style={{ width: p.confidence * 100 + "%" }} />
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}
              {guidance && (
                <div
                  style={{
                    padding: "10px 12px",
                    borderRadius: 8,
                    background: "var(--surface2)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <strong style={{ fontSize: 12, display: "block" }}>
                    General management guidance
                  </strong>
                  <small>{guidance}</small>
                </div>
              )}
              <small>
                Stage A uses an OpenCV prototype foliage ROI localizer (not a trained YOLO detector). Stage B runs MobileNetV2 FP32 + INT8 leaf verification. Grad-CAM &amp; severity percentages are not generated.
              </small>
            </div>
          ) : (
            <Empty
              text="Ready for inspection"
              detail="Upload a sample, select a held-out example, or capture an image."
            />
          )}
        </Card>
      </div>
      <Card
        title="Detection history"
        className="mt"
        action={
          <button className="button ghost" onClick={() => records.refresh()}>
            Refresh
          </button>
        }
      >
        {records.error && <Notice danger>{records.error}</Notice>}
        {records.data ? (
          <InspectionTable rows={records.data.inspections} />
        ) : (
          <Loading />
        )}
      </Card>
    </>
  );
}
