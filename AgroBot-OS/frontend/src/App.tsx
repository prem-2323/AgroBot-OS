import React, { useState } from "react";
import { useAgroBotSocket } from "./hooks/useAgroBotSocket";
import { api } from "./services/api";
import { Dashboard } from "./pages/Dashboard";
import { ManualDrive } from "./pages/ManualDrive";
import { RouteBuilder } from "./pages/RouteBuilder";
import { VisionDrive } from "./pages/VisionDrive";
import { DiseaseDetection } from "./pages/DiseaseDetection";
import { MissionHistory } from "./pages/MissionHistory";
import { HardwareMonitoring } from "./pages/HardwareMonitoring";
import { Reports } from "./pages/Reports";
import { Settings } from "./pages/Settings";

const NAV_ITEMS = [
  { id: "dashboard", label: "Overview", icon: "fa-solid fa-gauge-high" },
  { id: "manual", label: "Manual Drive", icon: "fa-solid fa-gamepad" },
  { id: "route", label: "Route Builder", icon: "fa-solid fa-route" },
  { id: "vision", label: "Vision Nav", icon: "fa-solid fa-eye" },
  { id: "disease", label: "AI Leaf Care", icon: "fa-solid fa-leaf" },
  { id: "history", label: "Missions", icon: "fa-solid fa-clock-rotate-left" },
  { id: "hardware", label: "Telemetry", icon: "fa-solid fa-microchip" },
  { id: "reports", label: "Analytics", icon: "fa-solid fa-chart-column" },
  { id: "settings", label: "Settings", icon: "fa-solid fa-gear" },
];

export default function App() {
  const [page, setPage] = useState("dashboard");
  const { state, connected, history, sendMove, sendStop, sendEstop } = useAgroBotSocket();

  const handleEstop = () => {
    sendEstop();
    api.triggerEstop().catch(() => {});
  };

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden bg-[#013230] text-[#f3ebdd] flex flex-col lg:flex-row">
      {/* Fixed Startup Sidebar */}
      <aside className="sticky top-0 z-30 border-b border-[#0d5753] bg-[#012321] lg:w-60 lg:h-screen lg:shrink-0 lg:border-b-0 lg:border-r flex flex-col justify-between overflow-hidden">
        <div>
          <div className="flex items-center justify-between px-4 py-3.5 border-b border-[#0d5753]">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#ff6a1f] text-[#012321] shadow-lg shadow-[#ff6a1f]/30">
                <i className="fa-solid fa-seedling text-lg" />
              </div>
              <div>
                <div className="text-sm font-extrabold tracking-tight text-[#f3ebdd]">
                  AgroBot<span className="text-[#ff6a1f]">.OS</span>
                </div>
                <div className="text-[10px] font-medium text-[#d4cab8]">
                  Autonomous AgTech Rover
                </div>
              </div>
            </div>
          </div>

          <nav className="flex gap-1 overflow-x-auto p-2 lg:flex-col lg:overflow-visible">
            {NAV_ITEMS.map((item) => {
              const active = page === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setPage(item.id)}
                  className={`flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold transition-all ${
                    active
                      ? "bg-[#ff6a1f] text-[#012321] shadow-md shadow-[#ff6a1f]/25"
                      : "text-[#d4cab8] hover:bg-[#02413e] hover:text-[#f3ebdd]"
                  }`}
                >
                  <i className={`${item.icon} w-4 text-center`} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="hidden lg:block p-3 m-2.5 rounded-xl bg-[#02413e] border border-[#0d5753]">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#ff6a1f]">
            <i className="fa-solid fa-robot mr-1" /> Edge AI Platform
          </div>
          <div className="mt-0.5 text-xs text-[#f3ebdd]/90">
            Pi 5 + ESP32 + ONNX Vision
          </div>
          <div className="text-[10px] text-[#d4cab8]">
            100% Offline Field Ready
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 lg:h-screen lg:overflow-hidden">
        {/* Fixed Top Bar */}
        <header className="shrink-0 z-20 flex flex-wrap items-center justify-between gap-2 border-b border-[#0d5753] bg-[#012321]/95 backdrop-blur px-4 py-2.5 lg:px-5">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`flex items-center gap-1.5 rounded-full px-3 py-1 font-semibold border ${
                connected
                  ? "border-[#0d5753] bg-[#02413e] text-[#f3ebdd]"
                  : "border-red-500/50 bg-red-950/70 text-red-200"
              }`}
            >
              <i
                className={`fa-solid fa-circle text-[8px] ${
                  connected ? "text-[#ff6a1f] animate-pulse" : "text-red-400"
                }`}
              />
              {connected ? "Rover Online" : "Reconnecting..."}
            </span>

            {state?.simulation_mode && (
              <span className="rounded-full bg-[#f3ebdd] px-3 py-1 text-[11px] font-bold tracking-wide text-[#013230]">
                <i className="fa-solid fa-flask mr-1 text-[#ff6a1f]" />
                SIMULATION MODE
              </span>
            )}
          </div>

          <div className="flex items-center gap-2.5">
            {state?.safety.estop_latched && (
              <button
                onClick={() => api.resetEstop()}
                className="rounded-xl border border-[#ff6a1f] bg-[#ff6a1f]/15 px-3.5 py-2 text-xs font-bold text-[#ff6a1f] hover:bg-[#ff6a1f]/25 transition"
              >
                <i className="fa-solid fa-rotate-right mr-1.5" />
                RESET E-STOP
              </button>
            )}
            <button
              onClick={handleEstop}
              className="flex items-center gap-1.5 rounded-xl bg-red-600 px-4 py-2 text-xs font-extrabold tracking-wide text-white shadow-lg shadow-red-950/60 hover:bg-red-500 transition"
            >
              <i className="fa-solid fa-triangle-exclamation" />
              EMERGENCY STOP
            </button>
          </div>
        </header>

        <main className="flex-1 min-h-0 overflow-y-auto p-3 lg:p-4 bg-gradient-to-br from-[#013230] via-[#013230] to-[#012321]">
          {!state ? (
            <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-10 text-center text-sm text-[#f3ebdd]">
              <i className="fa-solid fa-spinner fa-spin mr-2 text-[#ff6a1f]" />
              Connecting to AgroBot OS...
            </div>
          ) : (
            <>
              {page === "dashboard" && <Dashboard state={state} onNavigate={setPage} />}
              {page === "manual" && (
                <ManualDrive state={state} sendMove={sendMove} sendStop={sendStop} />
              )}
              {page === "route" && <RouteBuilder state={state} />}
              {page === "vision" && <VisionDrive state={state} />}
              {page === "disease" && <DiseaseDetection state={state} />}
              {page === "history" && <MissionHistory />}
              {page === "hardware" && <HardwareMonitoring state={state} history={history} />}
              {page === "reports" && <Reports />}
              {page === "settings" && <Settings />}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
