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
  ScanSearch,
  Scale,
  UserCheck,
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
  { id: "inspector", label: "Image Inspector", group: "Workspace", icon: ScanSearch },
  { id: "eval_lab", label: "Model Eval Lab", group: "Evaluation", icon: Cpu },
  { id: "comparison", label: "Model Comparison", group: "Evaluation", icon: BarChart3 },
  { id: "validation", label: "Real-World Validation", group: "Evaluation", icon: Scale },
  { id: "human", label: "Human Baseline", group: "Evaluation", icon: UserCheck },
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
        <div className="h-[68px] px-4 flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <div className="h-9 w-9 shrink-0 rounded-[11px] bg-gradient-to-br from-[#d2ff5c] to-[#b4ec2b] shadow-[0_4px_16px_-2px_rgba(198,255,61,0.28)] flex items-center justify-center">
              <ShieldCheck className="h-[18px] w-[18px] text-[#111113]" strokeWidth={2.5} />
            </div>
            {(!collapsed || isMobile) && (
              <div className="min-w-0">
                <div className="font-display text-[18px] font-bold leading-none text-[var(--text-primary)] truncate">SiteGuard</div>
                <div className="eyebrow mt-1 text-[#c6ff3d]/90 truncate">Benchmark Lab</div>
              </div>
            )}
          </div>
          {isMobile ? (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="w-7 h-7 rounded-md flex items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--fill)] hover:text-[var(--text-primary)] transition"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden md:flex w-7 h-7 rounded-md items-center justify-center text-[var(--text-muted)] hover:bg-[var(--fill)] hover:text-[var(--text-primary)] transition-colors duration-120"
            >
              {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
            </button>
          )}
        </div>

        <nav aria-label="Primary navigation" className="px-3 pt-2 flex flex-col gap-5">
          {GROUPS.map((group) => {
            const items = NAV_ITEMS.filter((i) => i.group === group);
            return (
              <div key={group} className="flex flex-col gap-1">
                {(!collapsed || isMobile) && (
                  <div className="eyebrow px-3 pb-1.5 text-[var(--text-muted)]">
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
                      className={`group relative w-full flex items-center gap-3 rounded-[12px] px-3 py-2.5 text-[14px] transition-all duration-150 ${
                        active
                          ? "bg-gradient-to-r from-[#ccff4d] to-[#b8ee2d] text-[#111113] font-semibold shadow-[0_6px_18px_-6px_rgba(198,255,61,0.4)]"
                          : "text-[var(--text-strong)] font-medium hover:bg-[var(--fill-strong)]"
                      }`}
                    >
                                            <Icon className={`h-[18px] w-[18px] shrink-0 ${active ? "text-[#111113]" : "text-[var(--text-secondary)]"}`} strokeWidth={active ? 2.25 : 1.75} />
                      {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>
      </div>

      <div className="m-3 rounded-[16px] bg-white/[0.05] border border-white/[0.08] p-3.5 flex flex-col gap-1 relative overflow-hidden">
        <div className="hazard-tape absolute inset-x-0 top-0 h-[3px] opacity-65" />
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${
              apiOnline ? "bg-[var(--lime)] shadow-[0_0_10px_var(--lime)]" : "bg-[var(--red)]"
            }`}
          />
          {(!collapsed || isMobile) && (
            <span className="text-[13px] font-medium text-[var(--text-primary)] truncate">
              {apiOnline ? "Backend connected" : "Backend offline"}
            </span>
          )}
        </div>
        {(!collapsed || isMobile) && (
          <p className="text-[12px] text-[var(--text-muted)] truncate">Testing What AI Actually Sees.</p>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[var(--bg-0)] text-[var(--text-primary)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-md focus:bg-[var(--blue)] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>
      {/* Mobile Sticky Top Bar */}
      <div className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b border-[var(--hairline)] glass px-4 py-3">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="rounded-full bg-[var(--fill)] p-2 text-[var(--text-primary)]"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="text-[15px] font-semibold tracking-tight text-[var(--text-primary)]">SiteGuard</span>
        </div>
        <StatusBadge variant={apiOnline ? "success" : "danger"}>
          {apiOnline ? "Live" : "Offline"}
        </StatusBadge>
      </div>

      {/* Mobile Slide-Over Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 md:hidden flex">
          <div className="fixed inset-0 bg-black/25 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-50 w-72 ink-surface shadow-[var(--shadow-modal)]">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Desktop Persistent Sidebar */}
      <aside
        className={`hidden md:flex sticky top-3 m-3 mr-0 h-[calc(100dvh-24px)] shrink-0 flex-col ink-surface rounded-[24px] border border-white/[0.08] shadow-[0_20px_50px_-20px_rgba(17,17,19,0.34)] transition-all duration-300 overflow-hidden ${
          collapsed ? "w-[74px]" : "w-[252px]"
        }`}
      >
        {sidebarContent(false)}
      </aside>

      {/* Main Workspace Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 h-[84px] border-b border-[var(--hairline)] glass px-5 md:px-10 flex items-center justify-between gap-4">
          <div className="flex flex-col min-w-0">
            <span className="eyebrow text-[var(--text-muted)] truncate">
              {activeItem?.group}
            </span>
            <h1 className="text-[30px] leading-9 font-bold text-[var(--text-primary)] truncate">
              {activeItem?.label}
            </h1>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <div className="hidden sm:flex items-center gap-2.5">
              {typeof totalTasks === "number" && (
                <StatusBadge variant="success" className="tabular-nums">
                  <span className="w-1.5 h-1.5 rounded-full bg-[var(--green)]" />
                  {totalTasks.toLocaleString()} verified tasks
                </StatusBadge>
              )}
              {typeof realRunsCount === "number" && (
                <StatusBadge variant="info" className="tabular-nums">
                  <span className="w-1.5 h-1.5 rounded-full bg-[var(--blue)]" />
                  {realRunsCount} live runs
                </StatusBadge>
              )}
            </div>
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-full bg-[var(--ink)] text-[var(--lime)] hover:bg-[var(--ink-2)] active:scale-[0.98] disabled:opacity-60 text-[13px] font-semibold transition-all duration-150"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
              <span>{refreshing ? "Syncing..." : lastSyncedAt ? `Synced ${lastSyncedAt}` : "Refresh"}</span>
            </button>
          </div>
        </header>

        <main id="main-content" className="flex-1 w-full max-w-[1320px] mx-auto px-5 md:px-10 py-8">
          <div key={activeTab} className="animate-lab-enter">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
