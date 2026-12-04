"use client";

import React, { useEffect, useState } from "react";
import { Maximize2 } from "lucide-react";
import { LightboxModal } from "@/components/ui";
import { assetUrl } from "@/services/api";

interface Props {
  src?: string;
  alt: string;
  bboxes?: number[][];
  boxLabels?: string[];
  showBoxes?: boolean;
  label?: string;
  expandable?: boolean;
  lightboxTitle?: string;
  highlightedIndex?: number | null;
  onHoverBox?: (idx: number | null) => void;
}

export function BboxOverlayImage({
  src,
  alt,
  bboxes = [],
  boxLabels,
  showBoxes = true,
  label,
  expandable = true,
  lightboxTitle,
  highlightedIndex = null,
  onHoverBox,
}: Props) {
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [modalBoxesVisible, setModalBoxesVisible] = useState(true);
  const [imageLoaded, setImageLoaded] = useState(false);

  useEffect(() => {
    setImageLoaded(false);
  }, [src]);

  if (!src) {
    return (
      <div className="aspect-video w-full rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-1)] flex items-center justify-center text-xs font-mono text-[var(--text-muted)]">
        No scene image rendered yet
      </div>
    );
  }

  const renderOverlaySvg = (visible: boolean, interactive: boolean) => {
    if (!visible || bboxes.length === 0) return null;
    return (
      <svg
        viewBox="0 0 1280 720"
        className={`absolute inset-0 w-full h-full ${interactive ? "" : "pointer-events-none"}`}
        preserveAspectRatio="xMidYMid meet"
      >
        {bboxes.map((box, idx) => {
          const [x1, y1, x2, y2] = box;
          const bw = Math.max(4, x2 - x1);
          const bh = Math.max(4, y2 - y1);
          const tagText = boxLabels?.[idx] ?? `EV #${idx + 1}`;
          const tagW = Math.max(54, tagText.length * 8 + 16);
          const tagY = y1 >= 26 ? y1 - 22 : y1 + 4;
          const isHot = highlightedIndex === idx;

          return (
            <g
              key={idx}
              onMouseEnter={() => interactive && onHoverBox?.(idx)}
              onMouseLeave={() => interactive && onHoverBox?.(null)}
              className={interactive ? "cursor-pointer" : undefined}
            >
              <rect
                x={x1}
                y={y1}
                width={bw}
                height={bh}
                rx={4}
                fill={isHot ? "rgba(0, 113, 227, 0.18)" : "rgba(0, 113, 227, 0.08)"}
                stroke="#0071E3"
                strokeWidth={isHot ? 3.5 : 2.5}
                strokeDasharray={isHot ? undefined : "8 5"}
              />
              <rect
                x={x1}
                y={tagY}
                width={tagW}
                height={20}
                rx={3}
                fill="#FFFFFF"
                stroke="#0071E3"
                strokeWidth={1.2}
              />
              <text
                x={x1 + tagW / 2}
                y={tagY + 14}
                textAnchor="middle"
                fill="#0071E3"
                fontSize="12"
                fontFamily="-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, sans-serif"
                fontWeight="600"
              >
                {tagText}
              </text>
            </g>
          );
        })}
      </svg>
    );
  };

  return (
    <>
      <div className="relative w-full aspect-video overflow-hidden rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-0)] group">
        <img
          src={assetUrl(src)}
          alt={alt}
          onLoad={() => setImageLoaded(true)}
          className="w-full h-full object-contain block"
        />
        {!imageLoaded && (
          <div className="absolute inset-0 flex items-center justify-center bg-[var(--bg-1)]">
            <span className="text-[12px] font-mono text-[var(--text-muted)] animate-pulse">Loading image…</span>
          </div>
        )}
        {renderOverlaySvg(showBoxes, Boolean(onHoverBox))}

        {expandable && (
          <button
            type="button"
            onClick={() => {
              setModalBoxesVisible(showBoxes);
              setLightboxOpen(true);
            }}
            aria-label={`Expand ${alt}`}
            title="Inspect full resolution"
            className="absolute top-2.5 left-2.5 w-7 h-7 rounded-md bg-[var(--bg-0)]/85 border border-[var(--hairline-strong)] text-[var(--text-primary)] hover:bg-[var(--bg-3)] hover:border-[var(--blue)]/50 flex items-center justify-center transition"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
        )}

        {label && (
          <div className="absolute bottom-2.5 left-2.5 rounded-md bg-[var(--bg-0)]/85 border border-[var(--hairline-strong)] px-2 py-0.5 text-[11px] font-mono text-[var(--text-strong)] backdrop-blur-xs">
            {label}
          </div>
        )}
      </div>

      <LightboxModal
        open={lightboxOpen}
        title={lightboxTitle || alt}
        onClose={() => setLightboxOpen(false)}
      >
        <div className="space-y-3">
          {bboxes.length > 0 && (
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono text-[var(--text-secondary)]">
                {bboxes.length} evidence region{bboxes.length === 1 ? "" : "s"} (1280×720px coordinate space)
              </span>
              <button
                type="button"
                onClick={() => setModalBoxesVisible((v) => !v)}
                className="rounded-md px-2.5 py-1 bg-[var(--blue)]/15 border border-[var(--blue)]/30 text-[var(--blue)] font-mono text-[12px] hover:bg-[var(--blue)]/25 transition"
              >
                {modalBoxesVisible ? "Hide EV Boxes" : "Show EV Boxes"}
              </button>
            </div>
          )}
          <div className="relative w-full aspect-video rounded-[10px] border border-[var(--hairline)] bg-[var(--bg-0)] overflow-hidden">
            <img src={assetUrl(src)} alt={alt} className="w-full h-full object-contain block" />
            {renderOverlaySvg(modalBoxesVisible, false)}
          </div>
        </div>
      </LightboxModal>
    </>
  );
}
