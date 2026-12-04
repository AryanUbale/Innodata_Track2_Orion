"use client";

import React from "react";

export type BadgeVariant = "neutral" | "info" | "success" | "warning" | "danger" | "violet";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-[var(--fill)] text-[var(--text-strong)] border-[var(--hairline-strong)]",
  info: "bg-[var(--blue)]/12 text-[var(--blue)] border-[var(--blue)]/25",
  success: "bg-[var(--green)]/12 text-[var(--green-text)] border-[var(--green)]/25",
  warning: "bg-[var(--orange)]/12 text-[var(--orange-text)] border-[var(--orange)]/25",
  danger: "bg-[var(--red)]/12 text-[var(--red-text)] border-[var(--red)]/25",
  violet: "bg-[var(--purple)]/12 text-[var(--purple-text)] border-[var(--purple)]/25",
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
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}
