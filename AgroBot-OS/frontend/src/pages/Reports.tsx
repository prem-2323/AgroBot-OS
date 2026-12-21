import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../services/api";

export const Reports: React.FC = () => {
  const [summary, setSummary] = useState<any>(null);

  useEffect(() => {
    api.getReportsSummary().then(setSummary).catch(() => {});
  }, []);

  const stats = summary?.disease_stats || [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
        <div>
          <h2 className="text-sm font-bold text-[#f3ebdd]">Disease &amp; Inspection Reports</h2>
          <p className="text-xs text-[#d4cab8]">
            Total inspections: {summary?.total_inspections ?? 0} · Total missions: {summary?.total_missions ?? 0}
          </p>
        </div>
        <a
          href="/api/reports/export.csv"
          className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-4 py-2 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f]"
        >
          <i className="fa-solid fa-download" /> Export CSV
        </a>
      </div>

      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
        <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
          Detections by Condition
        </h3>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={stats}>
              <CartesianGrid strokeDasharray="3 3" stroke="#0d5753" />
              <XAxis dataKey="label" stroke="#d4cab8" fontSize={11} />
              <YAxis stroke="#d4cab8" fontSize={11} allowDecimals={false} />
              <Tooltip
                contentStyle={{ backgroundColor: "#012321", borderColor: "#0d5753", color: "#f3ebdd" }}
              />
              <Bar dataKey="count" fill="#ff6a1f" radius={[6, 6, 0, 0]} name="Detections" />
              <Bar dataKey="spray_count" fill="#f3ebdd" radius={[6, 6, 0, 0]} name="Sprayed" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
};
