"use client";

import React from "react";

interface BarItem {
  label: string;
  value: number;
  max?: number;
  suffix?: string;
  colorClass?: string;
}

export function MetricBarList({ items }: { items: BarItem[] }) {
  if (!items.length) {
    return <p className="text-xs text-slate-500">No measurements recorded yet.</p>;
  }

  return (
    <div className="space-y-2.5">
      {items.map((item) => {
        const maxVal = item.max ?? 1;
        const pct = Math.max(0, Math.min(100, (item.value / maxVal) * 100));
        return (
          <div key={item.label} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-300 truncate pr-3">{item.label}</span>
              <span className="font-mono text-slate-200">
                {item.suffix === "%" ? `${(item.value * 100).toFixed(1)}%` : `${item.value}${item.suffix ?? ""}`}
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-slate-800/90 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${item.colorClass ?? "bg-sky-500"}`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
