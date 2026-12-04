"use client";

import React, { useState } from "react";

export interface HorizontalBarRow {
  label: string;
  value: number;
  displayValue?: string;
  color?: string;
  opacity?: number;
}

export function HorizontalSvgBarChart({
  rows,
  maxValue,
  ariaLabel,
  emptyText = "No measurements recorded yet.",
}: {
  rows: HorizontalBarRow[];
  maxValue?: number;
  ariaLabel: string;
  emptyText?: string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (!rows.length) {
    return <p className="text-xs text-[var(--text-muted)] py-4">{emptyText}</p>;
  }

  const maxVal = Math.max(1, maxValue ?? Math.max(...rows.map((r) => r.value)));
  const rowHeight = 31;
  const topPad = 10;
  const chartHeight = topPad + rows.length * rowHeight + 8;
  const labelEnd = 200;
  const barStart = 212;
  const barMaxWidth = 370;

  return (
    <svg viewBox={`0 0 640 ${chartHeight}`} className="w-full h-auto" role="img" aria-label={ariaLabel}>
      {[0, 0.25, 0.5, 0.75, 1].map((t, idx) => {
        const x = barStart + t * barMaxWidth;
        return (
          <line
            key={idx}
            x1={x}
            y1={6}
            x2={x}
            y2={chartHeight - 6}
            stroke={idx === 0 ? "rgba(0, 0, 0, 0.12)" : "rgba(0, 0, 0, 0.05)"}
            strokeWidth={1}
          />
        );
      })}

      {rows.map((row, idx) => {
        const y = topPad + idx * rowHeight;
        const width = Math.max(2, (row.value / maxVal) * barMaxWidth);
        const isHovered = hoveredIdx === idx;
        return (
          <g
            key={row.label}
            onMouseEnter={() => setHoveredIdx(idx)}
            onMouseLeave={() => setHoveredIdx(null)}
            className="cursor-default"
          >
            <text
              x={labelEnd}
              y={y + 13}
              textAnchor="end"
              fill={isHovered ? "#1D1D1F" : "#6E6E73"}
              fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
              fontSize="11"
            >
              {row.label.length > 26 ? `${row.label.slice(0, 24)}…` : row.label}
            </text>
            <rect
              x={barStart}
              y={y + 1}
              width={width}
              height={16}
              rx={2}
              fill={row.color ?? "#0071E3"}
              fillOpacity={isHovered ? 1 : row.opacity ?? 0.86}
              style={{ transition: "width 220ms cubic-bezier(0.2,0,0,1), fill-opacity 120ms ease" }}
            />
            <text
              x={barStart + width + 8}
              y={y + 13}
              textAnchor="start"
              fill="#1D1D1F"
              fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
              fontSize="11"
              fontWeight="600"
            >
              {row.displayValue ?? String(row.value)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export interface SegmentItem {
  label: string;
  value: number;
  color: string;
}

export function SegmentedProportionBar({
  segments,
  ariaLabel,
}: {
  segments: SegmentItem[];
  ariaLabel: string;
}) {
  const total = segments.reduce((acc, s) => acc + s.value, 0);
  if (total <= 0) {
    return <div className="h-3.5 w-full rounded-md bg-[var(--bg-1)] border border-[var(--hairline)]" />;
  }

  const width = 400;
  const gap = segments.filter((s) => s.value > 0).length > 1 ? 3 : 0;
  const usable = width - gap * (segments.filter((s) => s.value > 0).length - 1);
  let cursor = 0;

  return (
    <svg viewBox="0 0 400 14" className="w-full h-3.5" role="img" aria-label={ariaLabel}>
      {segments
        .filter((s) => s.value > 0)
        .map((s) => {
          const w = Math.max(4, (s.value / total) * usable);
          const x = cursor;
          cursor += w + gap;
          return <rect key={s.label} x={x} y={0} width={w} height={14} rx={2} fill={s.color} />;
        })}
    </svg>
  );
}

export interface GroupedSeries {
  name: string;
  color: string;
  values: Record<string, number | undefined>;
}

export function GroupedAccuracySvgChart({
  categories,
  series,
}: {
  categories: string[];
  series: GroupedSeries[];
}) {
  const [hoverInfo, setHoverInfo] = useState<string | null>(null);

  if (!categories.length || !series.length) {
    return <p className="text-xs text-[var(--text-muted)] py-6">No category metrics available yet.</p>;
  }

  const width = 640;
  const height = 240;
  const leftPad = 44;
  const rightPad = 16;
  const topPad = 20;
  const bottomY = 186;
  const plotH = bottomY - topPad;
  const plotW = width - leftPad - rightPad;
  const groupW = plotW / categories.length;
  const barW = Math.min(18, Math.max(8, (groupW - 14) / Math.max(1, series.length)));

  const shortLabel = (cat: string) => {
    const map: Record<string, string> = {
      object_counting: "Count",
      attribute_recognition: "Attr",
      spatial_reasoning: "Spatial",
      safety_violation_detection: "Safety",
      object_relationships: "Relate",
      scene_understanding: "Scene",
      occlusion_and_visibility: "Occlude",
      multi_step_reasoning: "Multi",
    };
    return map[cat] ?? cat.slice(0, 7).toUpperCase();
  };

  return (
    <div className="space-y-2">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-auto" role="img" aria-label="Category Accuracy Comparison">
        {[1, 0.75, 0.5, 0.25, 0].map((tick, idx) => {
          const y = topPad + (1 - tick) * plotH;
          return (
            <g key={tick}>
              <line
                x1={leftPad}
                y1={y}
                x2={width - rightPad}
                y2={y}
                stroke={idx === 4 ? "rgba(0, 0, 0, 0.14)" : "rgba(0, 0, 0, 0.06)"}
                strokeWidth={1}
              />
              <text
                x={leftPad - 8}
                y={y + 3}
                textAnchor="end"
                fill="#86868B"
                fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
                fontSize="10"
              >
                {Math.round(tick * 100)}%
              </text>
            </g>
          );
        })}

        {categories.map((cat, gIdx) => {
          const totalBarsW = series.length * barW + (series.length - 1) * 3;
          const groupCenter = leftPad + groupW * gIdx + groupW / 2;
          const startX = groupCenter - totalBarsW / 2;

          return (
            <g key={cat}>
              {series.map((s, sIdx) => {
                const val = s.values[cat];
                if (val === undefined) return null;
                const h = Math.max(2, val * plotH);
                const x = startX + sIdx * (barW + 3);
                const y = bottomY - h;
                return (
                  <rect
                    key={s.name}
                    x={x}
                    y={y}
                    width={barW}
                    height={h}
                    rx={2}
                    fill={s.color}
                    className="cursor-pointer transition-opacity hover:opacity-85"
                    onMouseEnter={() =>
                      setHoverInfo(`${s.name} • ${cat.replaceAll("_", " ")}: ${(val * 100).toFixed(1)}%`)
                    }
                    onMouseLeave={() => setHoverInfo(null)}
                  />
                );
              })}
              <text
                x={groupCenter}
                y={bottomY + 18}
                textAnchor="middle"
                fill="#6E6E73"
                fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
                fontSize="10"
              >
                {shortLabel(cat)}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="min-h-4 text-[12px] font-mono text-[var(--text-secondary)] text-right">
        {hoverInfo ?? "Hover any bar to inspect exact accuracy"}
      </div>
    </div>
  );
}

export interface ScatterPoint {
  id: string;
  label: string;
  latencyMs: number;
  accuracy: number;
  color: string;
}

export function LatencyAccuracyScatterChart({ points }: { points: ScatterPoint[] }) {
  if (!points.length) {
    return <p className="text-xs text-[var(--text-muted)] py-6">No latency/accuracy observations recorded yet.</p>;
  }

  const width = 560;
  const height = 225;
  const left = 48;
  const right = 532;
  const top = 24;
  const bottom = 178;

  const maxLat = Math.max(2000, ...points.map((p) => p.latencyMs * 1.15));
  const minAcc = Math.max(0, Math.min(0.5, ...points.map((p) => p.accuracy - 0.1)));
  const maxAcc = 1.0;

  const xPos = (lat: number) => left + (Math.min(maxLat, Math.max(0, lat)) / maxLat) * (right - left);
  const yPos = (acc: number) =>
    bottom - ((Math.max(minAcc, Math.min(maxAcc, acc)) - minAcc) / (maxAcc - minAcc)) * (bottom - top);

  const accTicks = [1.0, 0.75, 0.5, minAcc].filter((v, i, arr) => arr.indexOf(v) === i);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-auto" role="img" aria-label="Accuracy vs Inference Latency">
      {accTicks.map((tick) => {
        const y = yPos(tick);
        return (
          <g key={tick}>
            <line
              x1={left}
              y1={y}
              x2={right}
              y2={y}
              stroke={tick === minAcc ? "rgba(0, 0, 0, 0.14)" : "rgba(0, 0, 0, 0.05)"}
              strokeWidth={1}
            />
            <text
              x={left - 8}
              y={y + 3}
              textAnchor="end"
              fill="#86868B"
              fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
              fontSize="10"
            >
              {Math.round(tick * 100)}%
            </text>
          </g>
        );
      })}

      {[0, 0.25, 0.5, 0.75, 1].map((t) => {
        const latVal = Math.round(t * maxLat);
        const x = left + t * (right - left);
        return (
          <text
            key={t}
            x={x}
            y={bottom + 18}
            textAnchor="middle"
            fill="#86868B"
            fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
            fontSize="10"
          >
            {latVal >= 1000 ? `${(latVal / 1000).toFixed(1)}s` : `${latVal}ms`}
          </text>
        );
      })}

      {points.map((p, idx) => {
        const cx = xPos(p.latencyMs);
        const cy = yPos(p.accuracy);
        const anchor = cx > right - 90 ? "end" : cx < left + 90 ? "start" : "middle";
        const labelY = idx % 2 === 0 ? Math.max(14, cy - 11) : Math.min(bottom - 6, cy + 16);
        return (
          <g key={p.id}>
            <circle cx={cx} cy={cy} r={6} fill={p.color} fillOpacity={0.9} stroke="#FFFFFF" strokeWidth={1.5} />
            <text
              x={cx}
              y={labelY}
              textAnchor={anchor}
              fill={p.color}
              fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
              fontSize="10"
            >
              {`${p.label} (${(p.accuracy * 100).toFixed(1)}%)`}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export interface SlopeSeries {
  runId: string;
  base: number;
  ppeFlipped?: number;
  occluded: number;
  color: string;
}

export function CounterfactualSlopeSvgChart({ series }: { series: SlopeSeries[] }) {
  if (!series.length) {
    return (
      <p className="text-xs text-[var(--text-muted)] py-6">
        No counterfactual minimal-pair scores recorded for active runs.
      </p>
    );
  }

  const yPos = (acc: number) => 190 - Math.max(0, Math.min(1, acc)) * 156;

  return (
    <svg viewBox="0 0 600 230" className="w-full h-auto" role="img" aria-label="Counterfactual Degradation Slope Chart">
      <line x1="130" y1="26" x2="130" y2="196" stroke="rgba(0, 0, 0, 0.14)" strokeWidth="1" />
      <line x1="450" y1="26" x2="450" y2="196" stroke="rgba(0, 0, 0, 0.14)" strokeWidth="1" />

      <text x="130" y="216" textAnchor="middle" fill="#6E6E73" fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif" fontSize="11">
        Base scene
      </text>
      <text x="450" y="216" textAnchor="middle" fill="#AF52DE" fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif" fontSize="11">
        Occluded
      </text>

      {series.map((s, idx) => {
        const y1 = yPos(s.base);
        const y2 = yPos(s.occluded);
        const delta = ((s.occluded - s.base) * 100).toFixed(1);
        const sign = s.occluded >= s.base ? "+" : "";
        return (
          <g key={s.runId}>
            <line x1="130" y1={y1} x2="450" y2={y2} stroke={s.color} strokeWidth="2.2" />
            <circle cx="130" cy={y1} r="4.5" fill={s.color} />
            <circle cx="450" cy={y2} r="4.5" fill={s.color} />
            <text
              x="118"
              y={y1 + 4 + idx * 2}
              textAnchor="end"
              fill={s.color}
              fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
              fontSize="10"
            >
              {`${(s.base * 100).toFixed(1)}%`}
            </text>
            <text
              x="462"
              y={y2 + 4}
              textAnchor="start"
              fill={s.color}
              fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
              fontSize="10"
            >
              {`${(s.occluded * 100).toFixed(1)}% (${sign}${delta}%) • ${s.runId.slice(0, 16)}`}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
