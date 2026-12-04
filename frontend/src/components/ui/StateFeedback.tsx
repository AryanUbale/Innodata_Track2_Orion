"use client";

import React from "react";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";

export function LoadingSkeleton({ rows = 3, className = "" }: { rows?: number; className?: string }) {
  return (
    <div className={`space-y-3 animate-pulse ${className}`}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-12 w-full rounded-[18px] border border-[var(--hairline)] bg-[var(--bg-3)]/70" />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-[18px] border border-dashed border-[var(--hairline)] bg-[var(--bg-1)] p-8 text-center">
      <div className="mx-auto mb-3 flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--hairline)] bg-[var(--bg-3)] text-[var(--text-secondary)]">
        <Inbox className="h-4 w-4" />
      </div>
      <p className="text-sm font-medium text-[var(--text-primary)]">{title}</p>
      {description && <p className="mt-1 text-xs text-[var(--text-muted)] max-w-md mx-auto">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-[18px] border border-[var(--red)]/30 bg-[var(--red)]/10 px-4 py-3 text-xs text-[var(--red-text)]">
      <div className="flex items-center gap-2.5">
        <AlertCircle className="h-4 w-4 shrink-0 text-[var(--red-text)]" />
        <span className="font-mono">{message}</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-[10px] border border-[var(--red)]/40 bg-[var(--red)]/10 px-2.5 py-1 font-mono text-[12px] text-[var(--red-text)] hover:bg-[var(--red)]/20 transition"
        >
          <RefreshCw className="h-3 w-3" />
          Retry
        </button>
      )}
    </div>
  );
}
