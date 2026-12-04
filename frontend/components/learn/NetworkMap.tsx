// components/learn/NetworkMap.tsx
//
// Draws a network map from the learn pack's data: zones as dashed areas,
// devices as small icons in grid cells, cables as lines. Used by both kinds
// of network map exercise: "read" (click a device to answer) and "build"
// (drag parts in, click two devices to cable them).
//
// The map is a grid (12 x 8 cells). Every cell is CELL units square in the
// SVG's own coordinates, so the drawing scales to any width.

import type { PointerEvent as ReactPointerEvent, ReactNode } from "react";

import type { MapDevice, MapDeviceKind, MapZone } from "@/lib/api/learn";

export const CELL = 80;
// Room under the last row for its devices' labels.
export const MAP_FOOT = 30;

// Zones are told apart by colour. Never green (green means "held") and
// never amber (the attention colour).
const ZONE_COLORS = [
  "var(--comp-team-1)",
  "var(--comp-text-dim)",
  "var(--comp-team-2)",
  "var(--comp-team-3)",
  "var(--comp-telemetry)",
  "var(--comp-text-faint)",
  "var(--comp-team-1)",
  "var(--comp-team-2)",
];

const STROKE: Record<MapDeviceKind, string> = {
  internet: "var(--comp-text-dim)",
  router: "var(--comp-telemetry)",
  firewall: "var(--comp-signal)",
  switch: "var(--comp-text-dim)",
  wireless: "var(--comp-telemetry)",
  server: "var(--comp-team-2)",
  pc: "var(--comp-team-3)",
  laptop: "var(--comp-team-3)",
  printer: "var(--comp-text-dim)",
  iot: "var(--comp-team-1)",
};

/** A device's icon, drawn around (0, 0), about 50 units wide. */
export function DeviceIcon({ kind }: { kind: MapDeviceKind }) {
  const s = STROKE[kind];
  const box = { fill: "var(--comp-panel-alt)", stroke: s, strokeWidth: 2 };
  switch (kind) {
    case "internet":
      return <path d="M-26 9a13 13 0 0 1 3-24 17 17 0 0 1 31-4 13 13 0 0 1 20 15 10 10 0 0 1-4 13z" {...box} />;
    case "router":
      return (
        <g>
          <circle r={16} {...box} />
          <path d="M-9-4h15l-4-4M9 4h-15l4 4" fill="none" stroke={s} strokeWidth={2} />
        </g>
      );
    case "firewall":
      return (
        <g>
          <rect x={-18} y={-13} width={36} height={26} rx={2} {...box} />
          <path d="M-18-4h36M-18 5h36M-6-13v9M8-4v9M-9 5v8M6 5v8M11-13v9" stroke={s} strokeWidth={1.5} />
        </g>
      );
    case "switch":
      return (
        <g>
          <rect x={-22} y={-8} width={44} height={16} rx={2} {...box} />
          <path d="M-15 0h3M-7 0h3M1 0h3M9 0h3" stroke={s} strokeWidth={3} />
        </g>
      );
    case "wireless":
      return (
        <g>
          <rect x={-14} y={2} width={28} height={10} rx={2} {...box} />
          <path d="M-10-4a14 14 0 0 1 20 0M-6 0a8 8 0 0 1 12 0" fill="none" stroke={s} strokeWidth={2} />
        </g>
      );
    case "server":
      return (
        <g>
          <rect x={-11} y={-16} width={22} height={32} rx={2} {...box} />
          <path d="M-6-9h12M-6-3h12M-6 3h12" stroke={s} strokeWidth={2} />
        </g>
      );
    case "pc":
      return (
        <g>
          <rect x={-15} y={-13} width={30} height={20} rx={2} {...box} />
          <path d="M-6 14h12M0 7v7" stroke={s} strokeWidth={2} />
        </g>
      );
    case "laptop":
      return (
        <g>
          <rect x={-12} y={-11} width={24} height={16} rx={2} {...box} />
          <path d="M-17 9h34" stroke={s} strokeWidth={3} />
        </g>
      );
    case "printer":
      return (
        <g>
          <rect x={-16} y={-5} width={32} height={14} rx={2} {...box} />
          <rect x={-9} y={-14} width={18} height={9} {...box} />
          <path d="M-9 9v5h18v-5" fill="none" stroke={s} strokeWidth={2} />
        </g>
      );
    case "iot":
      return (
        <g>
          <rect x={-11} y={-11} width={22} height={22} rx={3} {...box} />
          <path d="M-11-4h-5M-11 4h-5M11-4h5M11 4h5M-4-11v-5M4-11v-5M-4 11v5M4 11v5" stroke={s} strokeWidth={2} />
        </g>
      );
  }
}

export function center(at: [number, number]): { x: number; y: number } {
  return { x: at[0] * CELL + CELL / 2, y: at[1] * CELL + CELL / 2 - 10 };
}

export interface DeviceMark {
  ring?: "you" | "pick" | "answer";
  dim?: boolean;
}

const RING_COLOR = { you: "var(--comp-signal)", pick: "var(--comp-signal)", answer: "var(--comp-telemetry)" };

export function NetworkMap({
  cols,
  rows,
  zones,
  devices,
  links,
  marks = {},
  cursor = "default",
  svgRef,
  onDevicePointerDown,
  onDeviceClick,
  onLinkClick,
  children,
  label,
}: {
  cols: number;
  rows: number;
  zones: MapZone[];
  devices: MapDevice[];
  links: [string, string][];
  marks?: Record<string, DeviceMark>;
  cursor?: string;
  svgRef?: React.Ref<SVGSVGElement>;
  onDevicePointerDown?: (id: string, e: ReactPointerEvent) => void;
  onDeviceClick?: (id: string) => void;
  onLinkClick?: (index: number) => void;
  children?: ReactNode;
  label: string;
}) {
  const placed = devices.filter((d): d is MapDevice & { at: [number, number] } => d.at !== null);
  const where = new Map(placed.map((d) => [d.id, center(d.at)]));
  return (
    <svg
      ref={svgRef}
      viewBox={`0 0 ${cols * CELL} ${rows * CELL + MAP_FOOT}`}
      className="block h-auto w-full touch-none select-none overflow-visible"
      role="img"
      aria-label={label}
    >
      {zones.map((z, i) => {
        const color = ZONE_COLORS[i % ZONE_COLORS.length];
        const [c, r, w, h] = z.area;
        return (
          <g key={z.id}>
            <rect
              x={c * CELL + 4}
              y={r * CELL + 4}
              width={w * CELL - 8}
              height={h * CELL - 8}
              rx={8}
              fill={color}
              fillOpacity={0.07}
              stroke={color}
              strokeOpacity={0.5}
              strokeDasharray="6 6"
            />
            <text x={c * CELL + 14} y={r * CELL + 24} fill={color} fontSize={17} fontWeight={600}
                  className="font-comp-display">
              {z.name}
            </text>
          </g>
        );
      })}
      {links.map(([a, b], i) => {
        const p = where.get(a);
        const q = where.get(b);
        if (!p || !q) return null;
        return (
          <g key={`${a}-${b}`} onClick={onLinkClick ? () => onLinkClick(i) : undefined}
             style={{ cursor: onLinkClick ? "pointer" : undefined }}>
            <line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke="var(--comp-line-strong)" strokeWidth={3} />
            {onLinkClick && <line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke="transparent" strokeWidth={16} />}
          </g>
        );
      })}
      {placed.map((d) => {
        const { x, y } = center(d.at);
        const mark = marks[d.id] ?? {};
        const ring = mark.ring ?? (d.you ? "you" : undefined);
        return (
          <g
            key={d.id}
            transform={`translate(${x},${y})`}
            opacity={mark.dim ? 0.5 : 1}
            style={{ cursor }}
            onPointerDown={onDevicePointerDown ? (e) => onDevicePointerDown(d.id, e) : undefined}
            onClick={onDeviceClick ? () => onDeviceClick(d.id) : undefined}
            role={onDeviceClick ? "button" : undefined}
            aria-label={onDeviceClick ? d.name : undefined}
          >
            <rect x={-CELL / 2} y={-CELL / 2 + 6} width={CELL} height={CELL} fill="transparent" />
            {ring && (
              <circle r={26} fill="none" stroke={RING_COLOR[ring]} strokeWidth={3}
                      strokeDasharray={ring === "pick" ? "5 4" : undefined} />
            )}
            <DeviceIcon kind={d.kind} />
            <text y={36} textAnchor="middle" fill="var(--comp-text)" fontSize={16} fontWeight={600}>
              {d.name}
              {d.you ? " (you)" : ""}
            </text>
            {d.labels.map((line, i) => (
              <text key={line} y={53 + i * 16} textAnchor="middle" fill="var(--comp-text-dim)" fontSize={15}
                    className="font-comp-mono">
                {line}
              </text>
            ))}
          </g>
        );
      })}
      {children}
    </svg>
  );
}
