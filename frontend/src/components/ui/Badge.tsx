"use client";

import React from "react";

export type BadgeVariant = "neutral" | "info" | "success" | "warning" | "danger" | "violet";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-zinc-800/80 text-zinc-300 border-zinc-700/80",
  info: "bg-sky-500/12 text-sky-300 border-sky-500/25",
  success: "bg-emerald-500/12 text-emerald-300 border-emerald-500/25",
  warning: "bg-amber-500/12 text-amber-300 border-amber-500/25",
  danger: "bg-rose-500/12 text-rose-300 border-rose-500/25",
  violet: "bg-violet-500/12 text-violet-300 border-violet-500/25",
};

export function StatusBadge({
  children,
  variant = "neutral",
  className = "",
}: {
  children: React.ReactNode;
  variant?: BadgeVariant;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-mono font-medium tracking-wide ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}
