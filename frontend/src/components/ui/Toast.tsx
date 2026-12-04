"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

type ToastKind = "success" | "error" | "info";

interface ToastItem {
  id: string;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  notify: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue>({ notify: () => {} });

export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback((message: string, kind: ToastKind = "info") => {
    const id = `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    setItems((prev) => [...prev.slice(-3), { id, kind, message }]);
    setTimeout(() => {
      setItems((prev) => prev.filter((item) => item.id !== id));
    }, 3600);
  }, []);

  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 left-4 right-4 sm:left-auto z-50 flex flex-col gap-2 sm:w-full sm:max-w-sm pointer-events-none"
      >
        {items.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-center justify-between gap-3 rounded-[10px] border px-3.5 py-2.5 text-xs shadow-xl backdrop-blur-md animate-lab-enter ${
              t.kind === "success"
                ? "border-[var(--green)]/30 bg-[var(--bg-2)]/95 text-[var(--green-text)]"
                : t.kind === "error"
                ? "border-[var(--red)]/35 bg-[var(--bg-2)]/95 text-[var(--red-text)]"
                : "border-[var(--blue)]/30 bg-[var(--bg-2)]/95 text-[var(--text-primary)]"
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              {t.kind === "success" && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[var(--green-text)]" />}
              {t.kind === "error" && <AlertCircle className="h-3.5 w-3.5 shrink-0 text-[var(--red-text)]" />}
              {t.kind === "info" && <Info className="h-3.5 w-3.5 shrink-0 text-[var(--blue)]" />}
              <span className="font-mono text-[12px] truncate">{t.message}</span>
            </div>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              aria-label="Dismiss notification"
              className="text-[var(--text-muted)] hover:text-[var(--text-primary)] transition"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
