// Where each node goes on the network map. Pure: no React, no DOM.
//
// The backend already chose each node's parent (the tree the map is drawn
// from) and the order of brothers and sisters. Here we only turn that into
// x and y: left to right, one column per step away from the core, one row
// per leaf. Parts of the map that are not joined to the core are drawn
// underneath, each with its own little heading.

import type { MapNode } from "@/lib/api/rangeAssets";

export const COLUMN = 200;
export const ROW = 34;
const ISLAND_GAP = 70;

export interface Placed {
  x: number;
  y: number;
}

export interface Layout {
  pos: Map<string, Placed>;
  visible: Set<string>;
  // Hidden descendants of each collapsed node (for the "+N" badge).
  hiddenCount: Map<string, number>;
  childrenOf: Map<string, string[]>;
  islandTops: { island: number; y: number; root: string }[];
  width: number;
  height: number;
}

export function childrenMap(nodes: MapNode[]): Map<string, string[]> {
  const out = new Map<string, string[]>();
  const sorted = [...nodes].sort((a, b) => a.order - b.order);
  for (const n of sorted) {
    if (n.parent == null) continue;
    const list = out.get(n.parent) ?? [];
    list.push(n.id);
    out.set(n.parent, list);
  }
  return out;
}

function countBelow(id: string, childrenOf: Map<string, string[]>): number {
  let total = 0;
  for (const kid of childrenOf.get(id) ?? []) total += 1 + countBelow(kid, childrenOf);
  return total;
}

export function layoutMap(nodes: MapNode[], collapsed: Set<string>): Layout {
  const childrenOf = childrenMap(nodes);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const pos = new Map<string, Placed>();
  const visible = new Set<string>();
  const hiddenCount = new Map<string, number>();
  const islandTops: Layout["islandTops"] = [];

  let cursor = 0;
  let maxDepth = 0;

  function place(id: string, depth: number): number {
    visible.add(id);
    maxDepth = Math.max(maxDepth, depth);
    const kids = childrenOf.get(id) ?? [];
    let y: number;
    if (kids.length === 0 || collapsed.has(id)) {
      if (kids.length && collapsed.has(id)) hiddenCount.set(id, countBelow(id, childrenOf));
      y = cursor;
      cursor += ROW;
    } else {
      const ys = kids.map((k) => place(k, depth + 1));
      y = (ys[0] + ys[ys.length - 1]) / 2;
    }
    pos.set(id, { x: depth * COLUMN, y });
    return y;
  }

  const roots = nodes
    .filter((n) => n.parent == null)
    .sort((a, b) => a.island - b.island || a.order - b.order);
  roots.forEach((root, i) => {
    if (i > 0) cursor += ISLAND_GAP;
    islandTops.push({ island: root.island, y: cursor - (i > 0 ? 30 : 0), root: root.id });
    place(root.id, 0);
  });

  // Nodes the tree never reached (should not happen): park them at the end.
  for (const n of nodes) {
    if (!pos.has(n.id) && byId.has(n.id)) {
      pos.set(n.id, { x: 0, y: cursor });
      visible.add(n.id);
      cursor += ROW;
    }
  }

  return {
    pos,
    visible,
    hiddenCount,
    childrenOf,
    islandTops,
    width: (maxDepth + 1) * COLUMN,
    height: Math.max(cursor, ROW),
  };
}

/** Every node above this one, nearest first. */
export function ancestors(id: string, byId: Map<string, MapNode>): string[] {
  const out: string[] = [];
  let cur = byId.get(id)?.parent ?? null;
  const seen = new Set<string>();
  while (cur && !seen.has(cur)) {
    seen.add(cur);
    out.push(cur);
    cur = byId.get(cur)?.parent ?? null;
  }
  return out;
}

// Team colours: never green, chartreuse or amber (design rule: green means
// territory held, amber is the signal colour).
const TEAM_COLOURS = [
  "#E85D5D", // crimson
  "#9D6FE0", // violet
  "#4E8DF5", // azure
  "#E05DB5", // magenta
  "#F08AA8", // rose
  "#7C8CF0", // periwinkle
  "#C9D2DE", // silver
  "#B07A55", // copper
];

function isGreenOrAmber(hex: string): boolean {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return true;
  const v = parseInt(m[1], 16);
  const r = (v >> 16) / 255;
  const g = ((v >> 8) & 255) / 255;
  const b = (v & 255) / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  if (max - min < 0.15) return false; // grey/white: fine
  let h = 0;
  if (max === r) h = ((g - b) / (max - min)) % 6;
  else if (max === g) h = (b - r) / (max - min) + 2;
  else h = (r - g) / (max - min) + 4;
  h = (h * 60 + 360) % 360;
  return h >= 30 && h <= 170; // amber through green
}

export function teamColours(teams: { id: string; color: string | null }[]): Map<string, string> {
  const out = new Map<string, string>();
  teams.forEach((t, i) => {
    const own = t.color && !isGreenOrAmber(t.color) ? t.color : null;
    out.set(t.id, own ?? TEAM_COLOURS[i % TEAM_COLOURS.length]);
  });
  return out;
}

/** A flat-top hexagon path centred on 0,0. */
export function hexPath(r: number): string {
  const pts: string[] = [];
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 3) * i;
    pts.push(`${(r * Math.cos(a)).toFixed(2)},${(r * Math.sin(a)).toFixed(2)}`);
  }
  return `M${pts.join("L")}Z`;
}
