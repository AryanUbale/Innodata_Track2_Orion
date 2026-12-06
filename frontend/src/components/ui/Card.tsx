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
  md: "p-6",
  lg: "p-7",
};

export function LabCard({ children, className = "", padding = "md" }: LabCardProps) {
  return (
    <div
      className={`rounded-[22px] bg-[var(--bg-2)] border border-[var(--hairline)] shadow-[var(--shadow-card)] transition-shadow duration-300 ${PAD_MAP[padding]} ${className}`}
    >
      {children}
    </div>
  );
}

interface SectionHeaderProps {
  title: string;
  subtitle?: string;
  eyebrow?: string;
  action?: React.ReactNode;
  className?: string;
}

export function SectionHeader({ title, subtitle, eyebrow, action, className = "" }: SectionHeaderProps) {
  return (
    <div className={`flex flex-wrap items-center justify-between gap-3 ${className}`}>
      <div className="min-w-0">
        {eyebrow && <div className="eyebrow text-[var(--text-muted)] mb-1">{eyebrow}</div>}
        <h2 className="font-display text-[19px] leading-snug font-bold text-[var(--text-primary)]">{title}</h2>
        {subtitle && <p className="mt-0.5 text-[13px] text-[var(--text-secondary)]">{subtitle}</p>}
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
  default: "text-[var(--text-primary)]",
  sky: "text-[var(--blue)]",
  emerald: "text-[var(--green-text)]",
  amber: "text-[var(--orange-text)]",
  rose: "text-[var(--red-text)]",
};

export function KpiCard({ label, value, sub, icon, accent = "default" }: KpiCardProps) {
  return (
    <LabCard className="hover:shadow-[var(--shadow-hover)]">
      <div className="flex items-start justify-between gap-2">
        <p className="text-[13px] font-medium text-[var(--text-secondary)]">{label}</p>
        {icon && <span className="text-[var(--text-muted)]">{icon}</span>}
      </div>
      <p className={`mt-3 text-[34px] leading-none font-semibold tracking-[-0.03em] tabular-nums ${ACCENT_CLASSES[accent]}`}>
        {value}
      </p>
      <p className="mt-2 text-[13px] text-[var(--text-muted)]">{sub}</p>
    </LabCard>
  );
}
