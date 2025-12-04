// frontend/components/forge-identicons.tsx
"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

// ------------------------------------------------------------
// Types
// ------------------------------------------------------------
export type ForgeIdenticonVariant =
  | "hexcell"
  | "packetstorm"
  | "matrixgrid"
  | "glyph"
  | "ringed"
  | "shield";

export interface ForgeIdenticonProps {
  seed: string;
  variant?: ForgeIdenticonVariant | null;
  accentColor?: string | null;
  className?: string;
}

// ------------------------------------------------------------
// Small deterministic helpers
// ------------------------------------------------------------

// Simple deterministic hash → 32-bit int
function hashString(str: string): number {
  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = (h << 5) - h + str.charCodeAt(i);
    h |= 0;
  }
  return Math.abs(h);
}

// Deterministic pseudo-random generator based on hash
function makeRng(seed: string) {
  let h = hashString(seed) || 1;
  return () => {
    // xorshift-ish
    h ^= h << 13;
    h ^= h >> 17;
    h ^= h << 5;
    h |= 0;
    return (h >>> 0) / 0xffffffff;
  };
}

// Hash → HSL string
function hashToHsl(seed: string, s = 70, l = 55): string {
  const h = hashString(seed) % 360;
  return `hsl(${h}deg ${s}% ${l}%)`;
}

// Build a little palette
function makePalette(seed: string, accentColor?: string | null) {
  const rng = makeRng(seed);
  const baseHue = hashString(seed + "base") % 360;
  const accentHue = (baseHue + 40 + Math.floor(rng() * 60)) % 360;

  const accent =
    accentColor && accentColor.trim().length > 0
      ? accentColor
      : `hsl(${accentHue}deg 72% 56%)`;

  const bg = `hsl(${baseHue}deg 25% 10%)`;
  const fg = `hsl(${baseHue}deg 30% 75%)`;
  const stroke = `hsl(${baseHue}deg 30% 40%)`;

  return { bg, fg, accent, stroke };
}

// Choose a default variant deterministically if not set
function pickVariant(seed: string): ForgeIdenticonVariant {
  const variants: ForgeIdenticonVariant[] = [
    "hexcell",
    "packetstorm",
    "matrixgrid",
    "glyph",
    "ringed",
    "shield",
  ];
  const idx = hashString(seed) % variants.length;
  return variants[idx];
}

// ------------------------------------------------------------
// Main public component
// ------------------------------------------------------------
export const ForgeIdenticon: React.FC<ForgeIdenticonProps> = ({
  seed,
  variant,
  accentColor,
  className,
}) => {
  const chosenVariant = (variant || pickVariant(seed)) as ForgeIdenticonVariant;
  const palette = makePalette(seed, accentColor ?? undefined);

  switch (chosenVariant) {
    case "hexcell":
      return (
        <HexCellIdenticon
          seed={seed}
          palette={palette}
          className={className}
        />
      );
    case "packetstorm":
      return (
        <PacketStormIdenticon
          seed={seed}
          palette={palette}
          className={className}
        />
      );
    case "matrixgrid":
      return (
        <MatrixGridIdenticon
          seed={seed}
          palette={palette}
          className={className}
        />
      );
    case "glyph":
      return (
        <GlyphIdenticon
          seed={seed}
          palette={palette}
          className={className}
        />
      );
    case "ringed":
      return (
        <RingedIdenticon
          seed={seed}
          palette={palette}
          className={className}
        />
      );
    case "shield":
    default:
      return (
        <ShieldIdenticon
          seed={seed}
          palette={palette}
          className={className}
        />
      );
  }
};

// ------------------------------------------------------------
// Shared internal types
// ------------------------------------------------------------
interface Palette {
  bg: string;
  fg: string;
  accent: string;
  stroke: string;
}

interface VariantProps {
  seed: string;
  palette: Palette;
  className?: string;
}

// ------------------------------------------------------------
// Variant 1: HexCell (Forge default-ish)
// ------------------------------------------------------------
const HexCellIdenticon: React.FC<VariantProps> = ({
  seed,
  palette,
  className,
}) => {
  const rng = makeRng(seed + "hexcell");

  // Hex path centered in viewBox 0..64
  const hexPath = "M32 4 L56 16 L56 40 L32 60 L8 40 L8 16 Z";

  const cells = Array.from({ length: 6 }).map((_, i) => {
    const angle = (i / 6) * Math.PI * 2;
    const radius = 14 + rng() * 4;
    const cx = 32 + Math.cos(angle) * radius;
    const cy = 32 + Math.sin(angle) * radius;
    const size = 5 + rng() * 4;
    const rotation = rng() * 360;
    const opacity = 0.5 + rng() * 0.4;

    return { cx, cy, size, rotation, opacity };
  });

  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("rounded-xl", className)}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={`hexgrad-${seed}`} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor={palette.accent} />
          <stop offset="100%" stopColor={palette.fg} />
        </linearGradient>
      </defs>

      <rect width="64" height="64" rx="12" fill={palette.bg} />

      {/* Outer hex frame */}
      <path
        d={hexPath}
        fill="none"
        stroke={palette.accent}
        strokeWidth={3}
        strokeLinejoin="round"
      />

      {/* Inner gradient fill hex */}
      <path
        d="M32 10 L50 19 L50 37 L32 54 L14 37 L14 19 Z"
        fill={`url(#hexgrad-${seed})`}
        opacity={0.9}
      />

      {/* Floating cells */}
      {cells.map((c, idx) => (
        <g
          key={idx}
          transform={`translate(${c.cx} ${c.cy}) rotate(${c.rotation})`}
        >
          <polygon
            points={hexPoints(c.size)
              .map((p) => `${p.x},${p.y}`)
              .join(" ")}
            fill={palette.bg}
            stroke={palette.stroke}
            strokeWidth={1}
            opacity={c.opacity}
          />
        </g>
      ))}
    </svg>
  );
};

function hexPoints(size: number) {
  const points: { x: number; y: number }[] = [];
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 3) * i - Math.PI / 6;
    points.push({
      x: Math.cos(a) * size,
      y: Math.sin(a) * size,
    });
  }
  return points;
}

// ------------------------------------------------------------
// Variant 2: PacketStorm (circuit board / packets)
// ------------------------------------------------------------
const PacketStormIdenticon: React.FC<VariantProps> = ({
  seed,
  palette,
  className,
}) => {
  const rng = makeRng(seed + "packetstorm");

  const traces = Array.from({ length: 5 }).map((_, i) => {
    const y = 10 + i * 10 + rng() * 4;
    const x1 = 8 + rng() * 10;
    const x2 = 56 - rng() * 10;
    const thickness = 1 + rng() * 1.5;
    return { x1, x2, y, thickness };
  });

  const nodes = Array.from({ length: 7 }).map((_, i) => {
    const x = 10 + rng() * 44;
    const y = 10 + rng() * 44;
    const r = 2 + rng() * 2;
    return { x, y, r };
  });

  const packets = Array.from({ length: 4 }).map((_, i) => {
    const y = 10 + i * 12 + rng() * 6;
    const x = 12 + rng() * 40;
    const w = 8 + rng() * 10;
    const h = 4 + rng() * 4;
    return { x, y, w, h };
  });

  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("rounded-xl", className)}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="12" fill={palette.bg} />

      {/* Faint grid */}
      <g stroke={palette.stroke} strokeWidth={0.5} opacity={0.25}>
        {Array.from({ length: 7 }).map((_, i) => {
          const p = 8 + i * 8;
          return (
            <React.Fragment key={i}>
              <line x1={p} y1={8} x2={p} y2={56} />
              <line x1={8} y1={p} x2={56} y2={p} />
            </React.Fragment>
          );
        })}
      </g>

      {/* Traces */}
      <g stroke={palette.accent} strokeLinecap="round">
        {traces.map((t, i) => (
          <line
            key={i}
            x1={t.x1}
            y1={t.y}
            x2={t.x2}
            y2={t.y}
            strokeWidth={t.thickness}
          />
        ))}
      </g>

      {/* Nodes */}
      <g>
        {nodes.map((n, i) => (
          <circle
            key={i}
            cx={n.x}
            cy={n.y}
            r={n.r}
            fill={palette.fg}
            stroke={palette.accent}
            strokeWidth={1}
          />
        ))}
      </g>

      {/* Packets */}
      <g>
        {packets.map((p, i) => (
          <rect
            key={i}
            x={p.x}
            y={p.y}
            width={p.w}
            height={p.h}
            rx={2}
            fill={palette.accent}
            opacity={0.85}
          />
        ))}
      </g>
    </svg>
  );
};

// ------------------------------------------------------------
// Variant 3: MatrixGrid (bit grid / glowy tiles)
// ------------------------------------------------------------
const MatrixGridIdenticon: React.FC<VariantProps> = ({
  seed,
  palette,
  className,
}) => {
  const bits = toBitGrid(seed, 7, 7);
  const cellSize = 64 / 7;

  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("rounded-xl", className)}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="12" fill={palette.bg} />

      {bits.map((row, y) =>
        row.map((on, x) => {
          if (!on) return null;
          const cx = x * cellSize;
          const cy = y * cellSize;
          const pad = 2;
          return (
            <rect
              key={`${x}-${y}`}
              x={cx + pad}
              y={cy + pad}
              width={cellSize - pad * 2}
              height={cellSize - pad * 2}
              rx={3}
              fill={palette.accent}
              opacity={0.65 + (x + y) * 0.01}
            />
          );
        })
      )}

      {/* Central highlight */}
      <rect
        x={16}
        y={16}
        width={32}
        height={32}
        rx={8}
        fill="none"
        stroke={palette.fg}
        strokeWidth={1.5}
        opacity={0.9}
      />
    </svg>
  );
};

function toBitGrid(seed: string, w: number, h: number): boolean[][] {
  const bits: boolean[][] = [];
  const rng = makeRng(seed + "grid");
  for (let y = 0; y < h; y++) {
    const row: boolean[] = [];
    for (let x = 0; x < w; x++) {
      // Keep symmetric-ish across vertical axis
      if (x < Math.floor(w / 2)) {
        row.push(rng() > 0.4);
      } else {
        row.push(row[w - 1 - x]);
      }
    }
    bits.push(row);
  }
  return bits;
}

// ------------------------------------------------------------
// Variant 4: Glyph (abstract hacker glyph / runes)
// ------------------------------------------------------------
const GlyphIdenticon: React.FC<VariantProps> = ({
  seed,
  palette,
  className,
}) => {
  const rng = makeRng(seed + "glyph");

  const strokes = Array.from({ length: 5 }).map((_, i) => {
    const x1 = 16 + rng() * 32;
    const y1 = 14 + rng() * 36;
    const x2 = 16 + rng() * 32;
    const y2 = 14 + rng() * 36;
    const w = 1 + rng() * 2;
    return { x1, y1, x2, y2, w };
  });

  const arcs = Array.from({ length: 3 }).map((_, i) => {
    const cx = 32 + (rng() - 0.5) * 10;
    const cy = 32 + (rng() - 0.5) * 10;
    const r = 8 + rng() * 8;
    const start = rng() * Math.PI * 2;
    const end = start + (Math.PI / 2) * (0.8 + rng() * 0.4);
    return { cx, cy, r, start, end };
  });

  const arcPath = (cx: number, cy: number, r: number, s: number, e: number) => {
    const x1 = cx + r * Math.cos(s);
    const y1 = cy + r * Math.sin(s);
    const x2 = cx + r * Math.cos(e);
    const y2 = cy + r * Math.sin(e);
    const largeArc = e - s > Math.PI ? 1 : 0;
    return `M${x1} ${y1} A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2}`;
  };

  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("rounded-xl", className)}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="12" fill={palette.bg} />

      {/* Inner rounded square */}
      <rect
        x={12}
        y={12}
        width={40}
        height={40}
        rx={10}
        fill="none"
        stroke={palette.accent}
        strokeWidth={2}
      />

      {/* Central rune */}
      <path
        d="M24 44 L24 20 L40 28 L32 32 L40 40"
        fill="none"
        stroke={palette.fg}
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Extra strokes */}
      {strokes.map((s, i) => (
        <line
          key={i}
          x1={s.x1}
          y1={s.y1}
          x2={s.x2}
          y2={s.y2}
          stroke={palette.accent}
          strokeWidth={s.w}
          strokeLinecap="round"
          opacity={0.6}
        />
      ))}

      {/* Arcs */}
      {arcs.map((a, i) => (
        <path
          key={i}
          d={arcPath(a.cx, a.cy, a.r, a.start, a.end)}
          fill="none"
          stroke={palette.fg}
          strokeWidth={1.5}
          opacity={0.75}
        />
      ))}
    </svg>
  );
};

// ------------------------------------------------------------
// Variant 5: Ringed (radar / orbital rings)
// ------------------------------------------------------------
const RingedIdenticon: React.FC<VariantProps> = ({
  seed,
  palette,
  className,
}) => {
  const rng = makeRng(seed + "ringed");

  const rings = [10, 16, 22].map((baseR) => {
    const jitter = rng() * 2;
    return baseR + jitter;
  });

  const dots = Array.from({ length: 5 }).map((_, i) => {
    const r = 10 + rng() * 14;
    const angle = rng() * Math.PI * 2;
    const cx = 32 + Math.cos(angle) * r;
    const cy = 32 + Math.sin(angle) * r;
    return { cx, cy, r };
  });

  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("rounded-xl", className)}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="12" fill={palette.bg} />

      {/* Center core */}
      <circle cx={32} cy={32} r={7} fill={palette.accent} />
      <circle
        cx={32}
        cy={32}
        r={11}
        fill="none"
        stroke={palette.fg}
        strokeWidth={1.5}
        opacity={0.9}
      />

      {/* Rings */}
      {rings.map((r, i) => (
        <circle
          key={i}
          cx={32}
          cy={32}
          r={r}
          fill="none"
          stroke={palette.accent}
          strokeWidth={1}
          opacity={0.5 + i * 0.15}
          strokeDasharray={i === 2 ? "3 4" : "0"}
        />
      ))}

      {/* Orbiting dots */}
      {dots.map((d, i) => (
        <circle
          key={i}
          cx={d.cx}
          cy={d.cy}
          r={1.8 + (i % 2)}
          fill={palette.fg}
        />
      ))}
    </svg>
  );
};

// ------------------------------------------------------------
// Variant 6: Shield (badge / crest)
// ------------------------------------------------------------
const ShieldIdenticon: React.FC<VariantProps> = ({
  seed,
  palette,
  className,
}) => {
  const rng = makeRng(seed + "shield");

  const topInset = 8 + rng() * 3;
  const bottomY = 54;
  const midCurve = 40 + rng() * 4;

  const shieldPath = `
    M16 ${topInset}
    L32 8
    L48 ${topInset}
    L48 ${midCurve}
    C48 ${midCurve + 4}, 42 ${bottomY}, 32 ${bottomY}
    C22 ${bottomY}, 16 ${midCurve + 4}, 16 ${midCurve}
    Z
  `;

  return (
    <svg
      viewBox="0 0 64 64"
      className={cn("rounded-xl", className)}
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="12" fill={palette.bg} />

      {/* Outer glow */}
      <path
        d={shieldPath}
        fill={palette.accent}
        opacity={0.3}
      />

      {/* Main shield */}
      <path
        d={shieldPath}
        fill={`url(#shield-grad-${seed})`}
        stroke={palette.accent}
        strokeWidth={1.8}
      />

      <defs>
        <linearGradient
          id={`shield-grad-${seed}`}
          x1="0%"
          y1="0%"
          x2="100%"
          y2="100%"
        >
          <stop offset="0%" stopColor={palette.fg} />
          <stop offset="100%" stopColor={palette.accent} />
        </linearGradient>
      </defs>

      {/* Center emblem: small hex & bar */}
      <g transform="translate(32 32)">
        <polygon
          points={hexPoints(6)
            .map((p) => `${p.x},${p.y}`)
            .join(" ")}
          fill={palette.bg}
          stroke={palette.fg}
          strokeWidth={1.2}
        />
        <rect
          x={-9}
          y={-1.5}
          width={18}
          height={3}
          rx={1.5}
          fill={palette.fg}
        />
      </g>
    </svg>
  );
};
