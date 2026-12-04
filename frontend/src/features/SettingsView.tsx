"use client";

import React, { useEffect, useState } from "react";
import { Activity, Check, Copy, Lock } from "lucide-react";
import {
  EmptyState,
  ErrorBanner,
  LabCard,
  LoadingSkeleton,
  SectionHeader,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { api, getApiBaseUrl } from "@/services/api";
import { SettingsStatus } from "@/types/siteguard";

const ENV_TEMPLATE = `# Google AI Studio (Gemini)
GEMINI_API_KEY=your_google_ai_studio_key
DEFAULT_GEMINI_MODEL=gemini-3.5-flash-lite

# Optional additional multimodal providers
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# Optional hardening / deployment
SITEGUARD_ENVIRONMENT=development
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
# SITEGUARD_API_KEY=change_me_to_protect_write_endpoints
MAX_CONCURRENT_JOBS=2`;

export function SettingsView() {
  const { notify } = useToast();
  const [settings, setSettings] = useState<SettingsStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [healthLatencyMs, setHealthLatencyMs] = useState<number | null>(null);
  const [testingHealth, setTestingHealth] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  async function loadSettings() {
    setLoading(true);
    setError(null);
    try {
      const t0 = performance.now();
      const [s, _h] = await Promise.all([api.settings(), api.health()]);
      setHealthLatencyMs(Math.round(performance.now() - t0));
      setSettings(s);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSettings();
  }, []);

  async function handleTestHealth() {
    setTestingHealth(true);
    try {
      const t0 = performance.now();
      await api.health();
      const ms = Math.round(performance.now() - t0);
      setHealthLatencyMs(ms);
      notify(`FastAPI backend healthy (${ms}ms)`, "success");
    } catch (err) {
      notify(`Health check failed: ${err instanceof Error ? err.message : String(err)}`, "error");
    } finally {
      setTestingHealth(false);
    }
  }

  async function copyText(id: string, value: string, label: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(id);
      notify(`Copied ${label}`, "info");
      setTimeout(() => setCopiedKey(null), 1600);
    } catch {
      notify("Clipboard copy unavailable", "error");
    }
  }

  if (loading && !settings) {
    return <LoadingSkeleton rows={4} />;
  }

  if (error) {
    return <ErrorBanner message={error} onRetry={loadSettings} />;
  }

  if (!settings) {
    return <EmptyState title="Settings unavailable" />;
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Section 1: FastAPI Telemetry Backend */}
      <LabCard className="rounded-[10px] flex flex-col gap-4">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--hairline)] pb-3">
          <div>
            <h2 className="text-[12px] font-semibold text-[var(--text-secondary)]">
              FastAPI Telemetry Backend
            </h2>
            <p className="text-xs text-[var(--text-muted)] mt-0.5">
              Local benchmark orchestrator & SQLite dataset endpoint connectivity
            </p>
          </div>
          <div className="flex items-center gap-2.5">
            <StatusBadge variant="success">
              HEALTHY{healthLatencyMs != null ? ` • ${healthLatencyMs}ms` : ""}
            </StatusBadge>
            <button
              type="button"
              onClick={handleTestHealth}
              disabled={testingHealth}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--hairline)] bg-[var(--bg-1)] hover:bg-[var(--bg-3)] px-3 py-1.5 font-mono text-[12px] text-[var(--text-primary)] transition"
            >
              <Activity className="h-3.5 w-3.5 text-[var(--blue)]" />
              {testingHealth ? "Checking..." : "Test Connection"}
            </button>
          </div>
        </header>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="lab-well rounded-md px-3.5 py-2.5">
            <span className="block font-mono text-[11px] text-[var(--text-muted)]">Active API Base URL</span>
            <span className="mt-1 block font-mono text-[var(--text-primary)]">{getApiBaseUrl()}</span>
          </div>
          <div className="lab-well rounded-md px-3.5 py-2.5">
            <span className="block font-mono text-[11px] text-[var(--text-muted)]">Credential Policy</span>
            <span className="mt-1 inline-flex items-center gap-1.5 font-mono text-[var(--green-text)]">
              <Lock className="h-3 w-3" /> Read-only server .env (keys never sent to browser)
            </span>
          </div>
          <div className="lab-well rounded-md px-3.5 py-2.5">
            <span className="block font-mono text-[11px] text-[var(--text-muted)]">Runtime</span>
            <span className="mt-1 block font-mono text-[var(--text-primary)]">
              v{settings.version ?? "1.0.0"} • {settings.environment ?? "development"}
            </span>
          </div>
          <div className="lab-well rounded-md px-3.5 py-2.5">
            <span className="block font-mono text-[11px] text-[var(--text-muted)]">Hardening & Workers</span>
            <span className="mt-1 block font-mono text-[var(--text-primary)]">
              {settings.security?.write_protection_enabled ? "Write API key ON" : "Write API key OFF"} •{" "}
              {settings.security?.rate_limit_per_minute ?? 30}/min •{" "}
              {settings.jobs?.max_concurrent_jobs ?? 2} job slots
            </span>
          </div>
        </div>
      </LabCard>

      {/* Section 2: Multimodal Provider Configuration */}
      <LabCard className="rounded-[10px] flex flex-col gap-4">
        <SectionHeader
          title="Multimodal Provider Configuration"
          subtitle="Live credential readiness reported from server environment variables"
        />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {Object.entries(settings.providers).map(([name, info]) => (
            <div key={name} className="lab-well rounded-md p-4 text-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold text-[var(--text-primary)]">{name}</span>
                <StatusBadge
                  variant={name === "mock_demo" ? "warning" : info.configured ? "success" : "neutral"}
                >
                  {name === "mock_demo"
                    ? "Isolated demo"
                    : info.configured
                    ? "Configured"
                    : "Not configured"}
                </StatusBadge>
              </div>
              <p className="font-mono text-[var(--text-secondary)]">Default model: {info.default_model}</p>
              {info.env_var && <p className="font-mono text-[var(--text-muted)]">Env var: {info.env_var}</p>}
              {info.note && <p className="text-[12px] text-[var(--orange-text)] pt-1">{info.note}</p>}
            </div>
          ))}
        </div>
      </LabCard>

      {/* Section 3: Storage Paths & .env Guide */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <LabCard className="lg:col-span-7 rounded-[10px] flex flex-col gap-4">
          <SectionHeader title="Storage & Persistence Paths" />
          <div className="space-y-2.5 text-xs">
            {[
              { id: "data_dir", label: "Data Directory", val: settings.storage.data_dir },
              { id: "experiments_dir", label: "Experiments Directory", val: settings.storage.experiments_dir },
              { id: "db_path", label: "SQLite Database", val: settings.storage.db_path },
            ].map((item) => (
              <div
                key={item.id}
                className="lab-well rounded-md px-3.5 py-2.5 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <span className="block font-mono text-[11px] text-[var(--text-muted)]">{item.label}</span>
                  <span className="font-mono text-[12px] text-[var(--text-primary)] break-all">{item.val}</span>
                </div>
                <button
                  type="button"
                  onClick={() => copyText(item.id, item.val, item.label)}
                  className="shrink-0 rounded-md border border-[var(--hairline)] bg-[var(--bg-2)] hover:bg-[var(--bg-3)] p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
                  aria-label={`Copy ${item.label}`}
                >
                  {copiedKey === item.id ? (
                    <Check className="h-3.5 w-3.5 text-[var(--green-text)]" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>
            ))}
          </div>
        </LabCard>

        <LabCard className="lg:col-span-5 rounded-[10px] flex flex-col gap-3">
          <SectionHeader
            title=".env Configuration Snippet"
            action={
              <button
                type="button"
                onClick={() => copyText("env_tpl", ENV_TEMPLATE, ".env snippet")}
                className="inline-flex items-center gap-1 rounded-md border border-[var(--hairline)] bg-[var(--bg-1)] hover:bg-[var(--bg-3)] px-2.5 py-1 font-mono text-[11px] text-[var(--text-primary)] transition"
              >
                {copiedKey === "env_tpl" ? (
                  <Check className="h-3 w-3 text-[var(--green-text)]" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
                {copiedKey === "env_tpl" ? "Copied" : "Copy Snippet"}
              </button>
            }
          />
          <pre className="lab-well rounded-md p-3.5 font-mono text-[12px] text-[var(--text-secondary)] overflow-x-auto leading-relaxed">
            {ENV_TEMPLATE}
          </pre>
          <p className="text-[12px] text-[var(--text-muted)]">
            Edit <code className="text-[var(--blue)]">.env</code> at the project root and restart the FastAPI backend to apply updated provider credentials.
          </p>
        </LabCard>
      </section>
    </div>
  );
}
