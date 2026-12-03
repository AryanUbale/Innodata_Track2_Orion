"use client";

import React, { useState } from "react";
import {
  Activity,
  BarChart3,
  Cpu,
  Eye,
  Factory,
  FileText,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";
import { StatusBadge } from "@/components/ui";

export const NAV_ITEMS = [
  { id: "overview", label: "Overview", group: "Workspace", icon: Activity },
  { id: "factory", label: "Scene Factory", group: "Workspace", icon: Factory },
  { id: "explorer", label: "Benchmark Explorer", group: "Workspace", icon: Eye },
  { id: "eval_lab", label: "Model Eval Lab", group: "Evaluation", icon: Cpu },
  { id: "comparison", label: "Model Comparison", group: "Evaluation", icon: BarChart3 },
  { id: "insights", label: "Research Insights", group: "Evaluation", icon: FileText },
  { id: "settings", label: "System Settings", group: "System", icon: Settings },
] as const;

const GROUPS = ["Workspace", "Evaluation", "System"] as const;

interface AppShellProps {
  activeTab: string;
  onSelectTab: (tab: string) => void;
  apiOnline: boolean;
  refreshing: boolean;
  lastSyncedAt?: string | null;
  onRefresh: () => void;
  totalTasks?: number;
  realRunsCount?: number;
  children: React.ReactNode;
}

export function AppShell({
  activeTab,
  onSelectTab,
  apiOnline,
  refreshing,
  lastSyncedAt,
  onRefresh,
  totalTasks,
  realRunsCount,
  children,
}: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const activeItem = NAV_ITEMS.find((n) => n.id === activeTab);

  function handleSelect(id: string) {
    onSelectTab(id);
    setMobileOpen(false);
  }

  const sidebarContent = (isMobile: boolean) => (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="h-16 px-4 border-b border-white/[0.08] flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <div className="h-8 w-8 shrink-0 rounded bg-sky-500/12 border border-sky-500/25 flex items-center justify-center">
              <ShieldCheck className="h-4 w-4 text-sky-400" />
            </div>
            {(!collapsed || isMobile) && (
              <div className="min-w-0">
                <div className="text-xs font-medium tracking-wide text-zinc-100 truncate">SITEGUARD AI</div>
                <div className="text-[10px] font-mono text-[#8b8b96] truncate">Benchmark Lab</div>
              </div>
            )}
          </div>
          {isMobile ? (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="w-7 h-7 rounded flex items-center justify-center text-zinc-400 hover:bg-white/[0.06] hover:text-zinc-100 transition"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden md:flex w-7 h-7 rounded items-center justify-center text-[#8b8b96] hover:bg-white/[0.06] hover:text-zinc-100 transition-colors duration-120"
            >
              {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            </button>
          )}
        </div>

        <nav aria-label="Primary navigation" className="p-3 flex flex-col gap-5">
          {GROUPS.map((group) => {
            const items = NAV_ITEMS.filter((i) => i.group === group);
            return (
              <div key={group} className="flex flex-col gap-1">
                {(!collapsed || isMobile) && (
                  <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#8b8b96]">
                    {group}
                  </div>
                )}
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleSelect(item.id)}
                      title={collapsed && !isMobile ? item.label : undefined}
                      className={`group relative w-full flex items-center gap-3 rounded px-3 py-2 text-[13px] font-medium transition-colors duration-120 ${
                        active
                          ? "bg-white/[0.06] text-zinc-100 border border-white/10"
                          : "text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-100 border border-transparent"
                      }`}
                    >
                      {active && (
                        <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-r bg-[#38bdf8]" />
                      )}
                      <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#38bdf8]" : "text-zinc-400 group-hover:text-zinc-200"}`} />
                      {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>
      </div>

      <div className="p-4 border-t border-white/[0.08] flex flex-col gap-1">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${
              apiOnline ? "bg-[#34d399]" : "bg-[#fb7185]"
            }`}
          />
          {(!collapsed || isMobile) && (
            <span className="font-mono text-[10px] text-zinc-200 truncate">
              {apiOnline ? "FastAPI Connected" : "Backend Offline"}
            </span>
          )}
        </div>
        {(!collapsed || isMobile) && (
          <p className="text-[11px] text-[#8b8b96] truncate">Testing What AI Actually Sees.</p>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#09090b] text-[#f4f4f5]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded focus:bg-[#38bdf8] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-[#09090b]"
      >
        Skip to main content
      </a>
      {/* Mobile Sticky Top Bar */}
      <div className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.08] bg-[#0d0f14]/95 backdrop-blur px-4 py-3">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="rounded border border-white/10 bg-[#12151c] p-1.5 text-zinc-200"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="text-xs font-semibold tracking-wider text-zinc-100">SITEGUARD AI</span>
        </div>
        <StatusBadge variant={apiOnline ? "success" : "danger"}>
          {apiOnline ? "LIVE" : "OFFLINE"}
        </StatusBadge>
      </div>

      {/* Mobile Slide-Over Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 md:hidden flex">
          <div className="fixed inset-0 bg-black/75 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-50 w-64 bg-[#0d0f14] border-r border-white/[0.08]">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Desktop Persistent Sidebar */}
      <aside
        className={`hidden md:flex shrink-0 flex-col border-r border-white/[0.08] bg-[#0d0f14] transition-all duration-200 ${
          collapsed ? "w-[68px]" : "w-[240px]"
        }`}
      >
        {sidebarContent(false)}
      </aside>

      {/* Main Workspace Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 h-16 border-b border-white/[0.08] bg-[#0d0f14]/90 backdrop-blur-md px-5 md:px-8 flex items-center justify-between gap-4">
          <div className="flex flex-col min-w-0">
            <span className="font-mono text-[11px] text-[#8b8b96] truncate">
              {activeItem?.group} / {activeItem?.label}
            </span>
            <h1 className="text-[18px] leading-6 font-semibold tracking-[-0.015em] text-zinc-100 truncate">
              {activeItem?.label}
            </h1>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <div className="hidden sm:flex items-center gap-2.5">
              {typeof totalTasks === "number" && (
                <StatusBadge variant="success" className="tabular-nums">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#34d399]" />
                  {totalTasks} VERIFIED TASKS
                </StatusBadge>
              )}
              {typeof realRunsCount === "number" && (
                <StatusBadge variant="info" className="tabular-nums">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#38bdf8]" />
                  {realRunsCount} LIVE RUNS
                </StatusBadge>
              )}
            </div>
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className="inline-flex items-center justify-center gap-2 px-3 py-1.5 rounded bg-[#12151c] text-zinc-100 border border-white/10 hover:bg-[#181c26] hover:border-white/15 disabled:opacity-60 text-xs font-medium transition-colors duration-120"
            >
              <RefreshCw className={`h-3.5 w-3.5 text-zinc-400 ${refreshing ? "animate-spin text-sky-400" : ""}`} />
              <span>{refreshing ? "Syncing..." : lastSyncedAt ? `Synced ${lastSyncedAt}` : "Refresh Telemetry"}</span>
            </button>
          </div>
        </header>

        <main id="main-content" className="flex-1 w-full max-w-[1280px] mx-auto px-5 md:px-8 py-6">
          <div key={activeTab} className="animate-lab-enter">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
