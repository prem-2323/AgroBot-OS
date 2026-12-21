import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { EventLogRecord, MissionRecord } from "../types";

export const MissionHistory: React.FC = () => {
  const [missions, setMissions] = useState<MissionRecord[]>([]);
  const [logs, setLogs] = useState<EventLogRecord[]>([]);

  useEffect(() => {
    api.getMissions().then((d) => setMissions(d.missions)).catch(() => {});
    api.getLogs().then((d) => setLogs(d.logs)).catch(() => {});
  }, []);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
        <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#f3ebdd]">
          <i className="fa-solid fa-clock-rotate-left text-[#ff6a1f]" />
          Completed &amp; Active Missions
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#0d5753] text-[#d4cab8]">
              <tr>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Mode</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#0d5753]/50">
              {missions.map((m) => (
                <tr key={m.id}>
                  <td className="py-2 pr-3 font-bold text-[#f3ebdd]">{m.name}</td>
                  <td className="py-2 pr-3 uppercase font-semibold text-[#ff6a1f]">{m.mode}</td>
                  <td className="py-2 pr-3 text-[#f3ebdd]">{m.status}</td>
                  <td className="py-2 pr-3 font-mono text-[#d4cab8]">{m.duration_sec}s</td>
                </tr>
              ))}
              {missions.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-4 text-center text-[#d4cab8]">
                    No missions recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
        <h3 className="mb-3 text-sm font-bold text-[#f3ebdd]">System Activity Log</h3>
        <div className="max-h-96 space-y-1.5 overflow-y-auto font-mono text-xs">
          {logs.map((log) => (
            <div key={log.id} className="border-b border-[#0d5753]/50 pb-1">
              <span className="text-[#d4cab8]">{log.timestamp.slice(0, 19).replace("T", " ")} </span>
              <span className="text-[#ff6a1f]">[{log.level}] </span>
              <span className="text-[#f3ebdd]/80">{log.source}: </span>
              <span className="text-[#f3ebdd]">{log.message}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
