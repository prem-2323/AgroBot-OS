import { useState } from "react";
import { Camera as CameraIcon, Download, FileImage, Leaf } from "lucide-react";
import { api, assetUrl } from "../services/api";
import { BotStateSnapshot, DiseaseResult, InspectionRecord } from "../types";
import {
  Action,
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
    [busy, setBusy] = useState(false);
  const records = useData(api.getDiseaseHistory, 3000);
  const samples = useData(api.getModels);
  const [sample, setSample] = useState("");
  const inspect = async (file?: File) => {
    setBusy(true);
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
  return (
    <>
      <SectionTitle
        title="AI Crop Scanner"
        description="Classify a close-up maize leaf using the on-device dual-head ONNX model."
        actions={
          <a
            className="button secondary"
            href={assetUrl("/api/reports/export.csv")}
          >
            <Download size={15} /> Export records
          </a>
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
                onChange={(e) => setSample(e.target.value)}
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
            <Loading />
          ) : shown ? (
            <div className="stack">
              {shown.image_path && (
                <img
                  className="result-image"
                  src={assetUrl(shown.image_path)}
                  alt="Inspected image"
                />
              )}
              <div>
                <ResultStatus status={shown.status} />
                <h2 style={{ fontSize: 24, marginTop: 7 }}>
                  {shown.condition
                    ? human(shown.condition)
                    : human(shown.status)}
                </h2>
                {shown.reason && (
                  <p style={{ color: "var(--muted)" }}>{shown.reason}</p>
                )}
              </div>
              <div className="label-value">
                Condition confidence<strong>{pct(shown.confidence)}</strong>
              </div>
              <div className="label-value">
                Maize presence score
                <strong>{pct(shown.maize_leaf_score)}</strong>
              </div>
              <div className="label-value">
                Inference latency
                <strong>
                  {shown.latency_ms == null ? "—" : shown.latency_ms + " ms"}
                </strong>
              </div>
              {shown.top_predictions?.length ? (
                <div>
                  <h3 style={{ fontSize: 13, marginBottom: 8 }}>
                    Top predictions
                  </h3>
                  {shown.top_predictions.map((p) => (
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
              <small>
                Grad-CAM is unavailable with the exported quantized inference
                graph. The current model exposes image-level scores.
              </small>
            </div>
          ) : (
            <Empty
              text="Ready for inspection"
              detail="Upload a sample or capture an image."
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
