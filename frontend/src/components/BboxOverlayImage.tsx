"use client";

import React from "react";
import { assetUrl } from "@/services/api";

interface Props {
  src?: string;
  alt: string;
  bboxes?: number[][];
  showBoxes?: boolean;
  label?: string;
}

export function BboxOverlayImage({ src, alt, bboxes = [], showBoxes = true, label }: Props) {
  if (!src) {
    return (
      <div className="aspect-video w-full rounded-lg border border-slate-800 bg-slate-900/60 flex items-center justify-center text-xs text-slate-500">
        No preview image
      </div>
    );
  }

  return (
    <div className="relative w-full overflow-hidden rounded-lg border border-slate-800 bg-black">
      <img src={assetUrl(src)} alt={alt} className="w-full h-auto block" />
      {showBoxes && bboxes.length > 0 && (
        <svg
          viewBox="0 0 1280 720"
          className="absolute inset-0 w-full h-full pointer-events-none"
          preserveAspectRatio="none"
        >
          {bboxes.map((box, idx) => {
            const [x1, y1, x2, y2] = box;
            return (
              <g key={idx}>
                <rect
                  x={x1}
                  y={y1}
                  width={Math.max(2, x2 - x1)}
                  height={Math.max(2, y2 - y1)}
                  fill="rgba(56, 189, 248, 0.12)"
                  stroke="#38bdf8"
                  strokeWidth={3}
                  strokeDasharray="8 4"
                />
                <rect x={x1} y={Math.max(0, y1 - 22)} width={64} height={20} fill="#0284c7" rx={3} />
                <text
                  x={x1 + 6}
                  y={Math.max(14, y1 - 7)}
                  fill="#ffffff"
                  fontSize="13"
                  fontFamily="monospace"
                  fontWeight="bold"
                >
                  EV #{idx + 1}
                </text>
              </g>
            );
          })}
        </svg>
      )}
      {label && (
        <div className="absolute top-2 left-2 rounded bg-slate-950/85 border border-slate-700 px-2 py-0.5 text-[11px] font-mono text-slate-300">
          {label}
        </div>
      )}
    </div>
  );
}
