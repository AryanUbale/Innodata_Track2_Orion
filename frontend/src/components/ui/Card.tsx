"use client";

import React from "react";

interface LabCardProps {
  children: React.ReactNode;
  className?: string;
  padding?: "none" | "sm" | "md" | "lg";
}

const PAD_MAP = {
  none: "",
  sm: "p-4",
  md: "p-5",
  lg: "p-6",
};

export function LabCard({ children, className = "", padding = "md" }: LabCardProps) {
  return (
    <div
      className={`rounded-xl border border-white/[0.08] bg-[#12151c] shadow-[0_1px_0_0_rgba(255,255,255,0.03)_inset] ${PAD_MAP[padding]} ${className}`}
    >
      {children}
    </div>
  );
}

interface SectionHeaderProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  className?: string;
}

export function SectionHeader({ title, subtitle, action, className = "" }: SectionHeaderProps) {
  return (
    <div className={`flex flex-wrap items-center justify-between gap-3 ${className}`}>
      <div>
        <h2 className="text-xs font-semibold uppercase tracking-[0.08em] text-zinc-300">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-zinc-500">{subtitle}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

interface KpiCardProps {
  label: string;
  value: string;
  sub: string;
  icon?: React.ReactNode;
  accent?: "default" | "sky" | "emerald" | "amber" | "rose";
}

const ACCENT_CLASSES = {
  default: "text-zinc-100",
  sky: "text-sky-400",
  emerald: "text-emerald-400",
  amber: "text-amber-400",
  rose: "text-rose-400",
};

export function KpiCard({ label, value, sub, icon, accent = "default" }: KpiCardProps) {
  return (
    <LabCard className="transition-colors hover:border-white/[0.14]">
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11px] font-medium uppercase tracking-[0.07em] text-zinc-400">{label}</p>
        {icon && <span className="text-zinc-500">{icon}</span>}
      </div>
      <p className={`mt-2.5 text-2xl font-semibold tracking-tight font-mono tabular-nums ${ACCENT_CLASSES[accent]}`}>
        {value}
      </p>
      <p className="mt-1.5 text-xs text-zinc-500">{sub}</p>
    </LabCard>
  );
}
