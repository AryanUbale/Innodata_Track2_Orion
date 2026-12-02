"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/services/api";
import { SettingsStatus } from "@/types/siteguard";

export function SettingsView() {
  const [settings, setSettings] = useState<SettingsStatus | null>(null);

  useEffect(() => {
    api.settings().then(setSettings).catch(() => {});
  }, []);

  if (!settings) {
    return <div className="text-sm text-slate-400">Loading provider configuration status...</div>;
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-4">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Multimodal Provider Configuration</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {Object.entries(settings.providers).map(([name, info]) => (
            <div key={name} className="rounded-lg border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold uppercase text-slate-100">{name}</span>
                <span className={`rounded px-2 py-0.5 font-mono text-[10px] ${info.configured ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-800 text-slate-400"}`}>
                  {info.configured ? "CONFIGURED" : "NOT CONFIGURED"}
                </span>
              </div>
              <p className="font-mono text-slate-400">Default model: {info.default_model}</p>
              {info.env_var && <p className="font-mono text-slate-500">Env var: {info.env_var}</p>}
              {info.note && <p className="text-amber-300/90 pt-1">{info.note}</p>}
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-slate-800 bg-[#0f1623] p-5 space-y-3 text-xs">
        <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Storage & Environment Setup</h3>
        <div className="rounded-lg bg-slate-950 border border-slate-800 p-4 font-mono text-slate-300 space-y-1">
          <div>Data Directory: {settings.storage.data_dir}</div>
          <div>Experiments Directory: {settings.storage.experiments_dir}</div>
          <div>SQLite DB: {settings.storage.db_path}</div>
        </div>
        <p className="text-slate-400">
          Add your Google AI Studio key inside <code className="text-sky-300">.env</code> at the project root (<code className="text-sky-300">GEMINI_API_KEY=...</code>) and restart the backend server to enable live Gemini evaluations.
        </p>
      </section>
    </div>
  );
}
