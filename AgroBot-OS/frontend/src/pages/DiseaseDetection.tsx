import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { BotStateSnapshot, DiseaseResult, InspectionRecord } from "../types";

export const DiseaseDetection: React.FC<{ state: BotStateSnapshot }> = ({ state }) => {
  const [result, setResult] = useState<DiseaseResult | null>(state.ai.last_result);
  const [history, setHistory] = useState<InspectionRecord[]>([]);
  const [spraySec, setSpraySec] = useState(2.0);
  const [moveDur, setMoveDur] = useState(2.0);
  const [moveSpeed, setMoveSpeed] = useState(28);
  const [maxCycles, setMaxCycles] = useState(5);
  const [autoSprayWater, setAutoSprayWater] = useState(false);
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadHistory = () => {
    api.getDiseaseHistory().then((d) => setHistory(d.inspections)).catch(() => {});
  };

  useEffect(() => {
    if (state.mode !== "ai") {
      api.setMode("ai").catch(() => {});
    }
    loadHistory();
  }, []);

  const handleInspectLive = async () => {
    setLoading(true);
    setStatusMsg(null);
    try {
      const res = await api.inspectLive();
      setResult(res);
      loadHistory();
    } catch (e: any) {
      setStatusMsg(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setStatusMsg(null);
    try {
      const res = await api.inspectUpload(file);
      setResult(res);
      loadHistory();
    } catch (err: any) {
      setStatusMsg(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleApproveSpray = async () => {
    if (!result?.inspection_id) return;
    try {
      await api.approveSpray(result.inspection_id, spraySec);
      setStatusMsg(`Water spray activated for ${spraySec}s (operator approved).`);
      loadHistory();
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  return (
    <div className="space-y-3">
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5 lg:col-span-2">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-[#f3ebdd]">
              <i className="fa-solid fa-camera mr-2 text-[#ff6a1f]" />
              Maize Leaf Inspection Camera
            </h2>
            <div className="flex gap-2">
              <button
                disabled={loading}
                onClick={handleInspectLive}
                className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-3.5 py-1.5 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f] disabled:opacity-50"
              >
                <i className="fa-solid fa-camera" />
                {loading ? "Analyzing..." : "Capture & Classify"}
              </button>
              <label className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#f3ebdd] px-3.5 py-1.5 text-xs font-bold text-[#013230] hover:bg-white">
                <i className="fa-solid fa-upload" />
                Upload Leaf
                <input type="file" accept="image/*" onChange={handleUpload} className="hidden" />
              </label>
            </div>
          </div>

          <div className="overflow-hidden rounded-xl border border-[#0d5753] bg-black h-48 lg:h-[220px]">
            <img src="/api/camera/stream" alt="AI Leaf Cam" className="h-full w-full object-cover" />
          </div>
        </div>

        <div className="space-y-3">
          <div className="rounded-2xl bg-[#f3ebdd] p-3.5 text-[#013230] space-y-2.5 shadow-md">
            <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-[#ff6a1f]">
              <i className="fa-solid fa-wand-magic-sparkles" /> ONNX Prediction
            </div>
            {result ? (
              <>
                <div className="rounded-xl bg-[#013230] p-2.5 text-[#f3ebdd]">
                  <div className="text-[11px] text-[#d4cab8]">Detected Status</div>
                  <div className="mt-0.5 text-base font-extrabold">
                    {result.status === "maize_leaf"
                      ? result.condition?.replace(/_/g, " ")
                      : "No Maize Leaf"}
                  </div>
                  <div className="mt-0.5 text-xs text-[#ff6a1f] font-semibold">
                    Confidence: {Math.round((result.confidence || 0) * 100)}% · Leaf Score:{" "}
                    {result.maize_leaf_score ?? "N/A"}
                  </div>
                </div>

                {result.image_path && (
                  <img
                    src={result.image_path}
                    alt="Captured leaf"
                    className="h-24 w-full rounded-xl border border-[#013230]/20 object-cover"
                  />
                )}

                {result.status === "maize_leaf" && result.condition !== "Healthy" && (
                  <div className="rounded-xl border border-[#ff6a1f]/40 bg-[#ff6a1f]/10 p-2.5 space-y-2">
                    <div className="text-xs font-bold text-[#013230]">
                      <i className="fa-solid fa-spray-can mr-1.5 text-[#ff6a1f]" />
                      Operator-Approved Water Spray
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="number"
                        min={0.5}
                        max={state.safety.pump_max_duration_sec}
                        step={0.5}
                        value={spraySec}
                        onChange={(e) => setSpraySec(Number(e.target.value))}
                        className="w-20 rounded-lg border border-[#013230]/30 bg-white px-2 py-1 text-xs font-bold text-[#013230]"
                      />
                      <span className="text-xs text-[#013230]/80">sec (water demo)</span>
                    </div>
                    <button
                      disabled={state.safety.estop_latched}
                      onClick={handleApproveSpray}
                      className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#ff6a1f] py-1.5 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f] disabled:opacity-40"
                    >
                      <i className="fa-solid fa-droplet" /> Approve &amp; Spray Water
                    </button>
                  </div>
                )}
              </>
            ) : (
              <p className="text-xs text-[#013230]/75">
                Click "Capture &amp; Classify" or upload a maize leaf photo to run ONNX inference.
              </p>
            )}
            {statusMsg && <div className="text-xs font-semibold text-[#013230]">{statusMsg}</div>}
          </div>
        </div>
      </div>

      {/* Autonomous Leaf-Detect -> Wait -> Spray -> Move Patrol */}
      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#f3ebdd]">
              <i className="fa-solid fa-robot mr-2 text-[#ff6a1f]" />
              Auto Leaf-Detect → Wait → Spray → Move Patrol
            </h3>
            <p className="text-xs text-[#d4cab8]">
              Stops to inspect leaf with ONNX, sprays water if diseased (with approval or water-demo auto-spray), then moves forward.
            </p>
          </div>
          <span className="rounded-full bg-[#f3ebdd] px-3 py-1 font-mono text-xs font-bold text-[#013230]">
            {state.ai_patrol.phase.toUpperCase()} · Cycle {state.ai_patrol.cycle}/{state.ai_patrol.max_cycles || maxCycles}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5 text-xs">
          <label className="space-y-1">
            <span className="text-[#d4cab8]">Move Duration (s)</span>
            <input
              type="number"
              min={0.5}
              max={15}
              step={0.5}
              value={moveDur}
              onChange={(e) => setMoveDur(Number(e.target.value))}
              className="w-full rounded-lg border border-[#0d5753] bg-[#012321] px-2.5 py-1 text-[#f3ebdd]"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[#d4cab8]">Move Speed (%)</span>
            <input
              type="number"
              min={10}
              max={state.safety.max_motor_speed}
              value={moveSpeed}
              onChange={(e) => setMoveSpeed(Number(e.target.value))}
              className="w-full rounded-lg border border-[#0d5753] bg-[#012321] px-2.5 py-1 text-[#f3ebdd]"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[#d4cab8]">Spray Time (s)</span>
            <input
              type="number"
              min={0.5}
              max={state.safety.pump_max_duration_sec}
              step={0.5}
              value={spraySec}
              onChange={(e) => setSpraySec(Number(e.target.value))}
              className="w-full rounded-lg border border-[#0d5753] bg-[#012321] px-2.5 py-1 text-[#f3ebdd]"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[#d4cab8]">Cycles</span>
            <input
              type="number"
              min={1}
              max={50}
              value={maxCycles}
              onChange={(e) => setMaxCycles(Number(e.target.value))}
              className="w-full rounded-lg border border-[#0d5753] bg-[#012321] px-2.5 py-1 text-[#f3ebdd]"
            />
          </label>
          <label className="flex items-center gap-2 pt-4 cursor-pointer">
            <input
              type="checkbox"
              checked={autoSprayWater}
              onChange={(e) => setAutoSprayWater(e.target.checked)}
              className="accent-[#ff6a1f]"
            />
            <span className="text-[#f3ebdd] font-medium">Auto-Spray Water Demo</span>
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="text-xs font-medium text-[#ff6a1f]">{state.ai_patrol.message}</div>
          <div className="flex flex-wrap gap-2">
            {state.ai_patrol.phase === "awaiting_spray_approval" && (
              <>
                <button
                  onClick={() => api.respondAiPatrol("spray").then(loadHistory)}
                  className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-3.5 py-1.5 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f]"
                >
                  <i className="fa-solid fa-droplet" /> Approve Spray &amp; Move
                </button>
                <button
                  onClick={() => api.respondAiPatrol("skip")}
                  className="flex items-center gap-1.5 rounded-xl bg-[#f3ebdd] px-3.5 py-1.5 text-xs font-bold text-[#013230]"
                >
                  <i className="fa-solid fa-forward-step" /> Skip &amp; Move
                </button>
              </>
            )}
            {!state.ai_patrol.running ? (
              <button
                disabled={state.safety.estop_latched}
                onClick={() =>
                  api.startAiPatrol({
                    move_duration_sec: moveDur,
                    move_speed: moveSpeed,
                    spray_duration_sec: spraySec,
                    auto_spray_water: autoSprayWater,
                    max_cycles: maxCycles,
                  })
                }
                className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-4 py-1.5 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f] disabled:opacity-40"
              >
                <i className="fa-solid fa-play" /> Start Auto Patrol
              </button>
            ) : (
              <button
                onClick={() => api.stopAiPatrol()}
                className="flex items-center gap-1.5 rounded-xl bg-red-600 px-4 py-1.5 text-xs font-bold text-white hover:bg-red-500"
              >
                <i className="fa-solid fa-stop" /> Stop Patrol
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Inspection History Table */}
      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
        <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
          <i className="fa-solid fa-list-check mr-1.5" /> Recent Leaf Inspections
        </h3>
        <div className="max-h-28 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#0d5753] text-[#d4cab8]">
              <tr>
                <th className="py-1.5 pr-3">ID</th>
                <th className="py-1.5 pr-3">Time</th>
                <th className="py-1.5 pr-3">Condition</th>
                <th className="py-1.5 pr-3">Confidence</th>
                <th className="py-1.5 pr-3">Sprayed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#0d5753]/50">
              {history.slice(0, 12).map((row) => (
                <tr key={row.id}>
                  <td className="py-1.5 pr-3 font-mono text-[#ff6a1f]">#{row.id}</td>
                  <td className="py-1.5 pr-3 text-[#d4cab8]">{row.timestamp.slice(0, 19).replace("T", " ")}</td>
                  <td className="py-1.5 pr-3 font-bold text-[#f3ebdd]">
                    {row.status === "maize_leaf" ? row.condition?.replace(/_/g, " ") : "No Maize Leaf"}
                  </td>
                  <td className="py-1.5 pr-3">{Math.round((row.confidence || 0) * 100)}%</td>
                  <td className="py-1.5 pr-3">
                    {row.sprayed ? (
                      <span className="font-semibold text-[#ff6a1f]">Yes ({row.spray_duration_sec}s)</span>
                    ) : (
                      <span className="text-[#d4cab8]/70">No</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
