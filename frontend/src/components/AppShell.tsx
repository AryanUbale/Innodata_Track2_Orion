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
        <div className="flex items-center justify-between gap-2 px-2 py-3 border-b border-white/[0.07] mb-4">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-8 w-8 shrink-0 rounded-lg bg-sky-500/12 border border-sky-500/30 flex items-center justify-center">
              <ShieldCheck className="h-4 w-4 text-sky-400" />
            </div>
            {(!collapsed || isMobile) && (
              <div className="min-w-0">
                <div className="text-xs font-semibold tracking-wider text-zinc-100 truncate">SITEGUARD AI</div>
                <div className="text-[10px] font-mono text-zinc-500 truncate">Benchmark Lab</div>
              </div>
            )}
          </div>
          {isMobile ? (
            <button
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="rounded-md p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            <button
              onClick={() => setCollapsed((c) => !c)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden md:flex rounded-md p-1 text-zinc-500 hover:bg-zinc-800/80 hover:text-zinc-200 transition"
            >
              {collapsed ? <PanelLeftOpen className="h-3.5 w-3.5" /> : <PanelLeftClose className="h-3.5 w-3.5" />}
            </button>
          )}
        </div>

        <nav className="space-y-4">
          {GROUPS.map((group) => {
            const items = NAV_ITEMS.filter((i) => i.group === group);
            return (
              <div key={group} className="space-y-1">
                {(!collapsed || isMobile) && (
                  <div className="px-2.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-zinc-500">
                    {group}
                  </div>
                )}
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => handleSelect(item.id)}
                      title={collapsed && !isMobile ? item.label : undefined}
                      className={`group relative w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                        active
                          ? "bg-white/[0.06] text-zinc-100 border border-white/[0.1]"
                          : "text-zinc-400 hover:bg-white/[0.03] hover:text-zinc-200 border border-transparent"
                      }`}
                    >
                      {active && (
                        <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-sky-400" />
                      )}
                      <Icon className={`h-4 w-4 shrink-0 ${active ? "text-sky-400" : "text-zinc-500 group-hover:text-zinc-300"}`} />
                      {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>
      </div>

      <div className="mt-6 pt-3 border-t border-white/[0.07] px-2 text-[11px] font-mono">
        <div className="flex items-center gap-2">
          <span className={`h-2 w-2 shrink-0 rounded-full ${apiOnline ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]" : "bg-rose-500"}`} />
          {(!collapsed || isMobile) && (
            <span className="text-zinc-400 truncate">{apiOnline ? "FastAPI Connected" : "Backend Offline"}</span>
          )}
        </div>
        {(!collapsed || isMobile) && (
          <p className="mt-1.5 text-[10px] text-zinc-600 truncate">Testing What AI Actually Sees.</p>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#09090b] text-zinc-100">
      {/* Mobile Sticky Top Bar */}
      <div className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.08] bg-[#0d0f14]/95 backdrop-blur px-4 py-3">
        <div className="flex items-center gap-2.5">
          <button
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="rounded-lg border border-white/[0.08] bg-[#12151c] p-1.5 text-zinc-300"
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
          <div className="fixed inset-0 bg-black/70 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-50 w-64 bg-[#0d0f14] border-r border-white/[0.08] p-4">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Desktop Sidebar */}
      <aside
        className={`hidden md:flex shrink-0 flex-col border-r border-white/[0.08] bg-[#0d0f14] p-3 transition-all duration-200 ${
          collapsed ? "w-[68px]" : "w-60"
        }`}
      >
        {sidebarContent(false)}
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 border-b border-white/[0.08] bg-[#09090b]/90 backdrop-blur px-5 md:px-8 py-4">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 text-[11px] font-mono text-zinc-500">
                <span>{activeItem?.group}</span>
                <span>/</span>
                <span className="text-zinc-300">{activeItem?.label}</span>
              </div>
              <h1 className="mt-0.5 text-lg font-semibold tracking-tight text-zinc-100">
                {activeItem?.label}
              </h1>
            </div>

            <div className="flex items-center gap-2.5">
              {typeof totalTasks === "number" && (
                <StatusBadge variant="info" className="hidden sm:inline-flex">
                  {totalTasks} VERIFIED TASKS
                </StatusBadge>
              )}
              {typeof realRunsCount === "number" && (
                <StatusBadge variant={realRunsCount > 0 ? "success" : "neutral"} className="hidden sm:inline-flex">
                  {realRunsCount} LIVE RUNS
                </StatusBadge>
              )}
              <button
                onClick={onRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-[#12151c] hover:bg-[#181c26] disabled:opacity-60 px-3 py-1.5 text-xs font-mono text-zinc-200 transition"
              >
                <RefreshCw className={`h-3.5 w-3.5 text-sky-400 ${refreshing ? "animate-spin" : ""}`} />
                Refresh Telemetry
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 px-5 md:px-8 py-6">
          <div className="max-w-7xl mx-auto">{children}</div>
        </main>
      </div>
    </div>
  );
}
