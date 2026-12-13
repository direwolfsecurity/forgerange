// Where each node goes on the network map. Pure: no React, no DOM.
//
// The backend already chose each node's parent (the tree the map is drawn
// from) and the order of brothers and sisters. Here we only turn that into
// x and y: see hubLayout below.

import type { MapNode } from "@/lib/api/rangeAssets";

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

// ---------------------------------------------------------------- hub layout
//
// The layout the map uses (Tim, 2026-12-13): the core in the middle, the two
// biggest branches (the edge routers and everything behind them) to the left
// and right, and every core network with no router or firewall behind it
// (grey, white, red, uplink, city, targets) drawn as a "cloud" box stacked
// above and below the core. Inside a branch each team network is one row:
// edge -> (link -> team router ->) company network -> firewall -> inside.
// Firewalls are lined up in one column whether or not a team router sits in
// front of them, so a row with no router just has a longer line.
// Parts not joined to the core go underneath, read left to right.

// One step away from the core. Devices are two steps apart with their
// network half way between them, on the line.
export const HUB_COLUMN = 100;
const HUB_ROW = 56;
const CLOUD_CELL_W = 110;
const CLOUD_CELL_H = 64;
const CLOUD_PAD = 14;
const CLOUD_GAP = 26;
const SIDE_GAP = 70;

export function netWidth(n: { name: string; inside_of?: string | null }): number {
  const text = n.inside_of ? "inside" : n.name;
  return Math.max(56, text.length * 6.6 + 18);
}

export interface Cloud {
  id: string; // the cloud's network node id
  x: number; // top-left
  y: number;
  w: number;
  h: number;
  above: boolean;
  empty: boolean; // nothing shown inside: drawn as just the network
}

export interface HubLayout extends Layout {
  clouds: Cloud[];
  inCloud: Set<string>;
  side: Map<string, -1 | 0 | 1>;
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

const BRANCH_KINDS = new Set(["router", "switch", "firewall"]);

export function hubLayout(nodes: MapNode[], collapsed: Set<string>): HubLayout {
  const childrenOf = childrenMap(nodes);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const pos = new Map<string, Placed>();
  const visible = new Set<string>();
  const hiddenCount = new Map<string, number>();
  const side = new Map<string, -1 | 0 | 1>();
  const clouds: Cloud[] = [];
  const inCloud = new Set<string>();
  const islandTops: Layout["islandTops"] = [];

  const roots = nodes
    .filter((n) => n.parent == null)
    .sort((a, b) => a.island - b.island || a.order - b.order);
  const core = roots.find((r) => r.island === 0) ?? roots[0];

  const kidsOf = (id: string) => childrenOf.get(id) ?? [];
  function subtree(id: string): string[] {
    const out: string[] = [];
    const stack = [...kidsOf(id)];
    while (stack.length) {
      const cur = stack.pop()!;
      out.push(cur);
      stack.push(...kidsOf(cur));
    }
    return out;
  }
  function leaves(id: string): number {
    const kids = kidsOf(id);
    return kids.length ? kids.reduce((t, k) => t + leaves(k), 0) : 1;
  }

  if (!core) {
    return { pos, visible, hiddenCount, childrenOf, islandTops, width: 0, height: 0,
      clouds, inCloud, side, minX: 0, minY: 0, maxX: 0, maxY: 0 };
  }

  pos.set(core.id, { x: 0, y: 0 });
  visible.add(core.id);
  side.set(core.id, 0);

  // ---- sort the core's networks into branches and clouds
  const branches: string[] = [];
  const cloudNets: string[] = [];
  for (const kid of kidsOf(core.id)) {
    const isBranch = subtree(kid).some((id) => {
      const n = byId.get(id);
      return n?.type === "device" && BRANCH_KINDS.has(n.kind);
    });
    (isBranch ? branches : cloudNets).push(kid);
  }
  const biggest = [...branches].sort((a, b) => leaves(b) - leaves(a)).slice(0, 2);
  biggest.sort((a, b) => (byId.get(a)!.order - byId.get(b)!.order));
  const leftRoots: string[] = biggest[0] ? [biggest[0]] : [];
  const rightRoots: string[] = biggest[1] ? [biggest[1]] : [];
  for (const b of branches) {
    if (biggest.includes(b)) continue;
    const l = leftRoots.reduce((t, r) => t + leaves(r), 0);
    const r = rightRoots.reduce((t, x) => t + leaves(x), 0);
    (l <= r ? leftRoots : rightRoots).push(b);
  }

  // ---- clouds: a grid of devices under (or over) their network's pill
  const cloudSize = new Map<string, { w: number; h: number; cols: number }>();
  for (const id of cloudNets) {
    const net = byId.get(id)!;
    const members = subtree(id);
    const folded = collapsed.has(id) && members.length > 0;
    const shown = folded ? 0 : members.length;
    const cols = shown ? Math.min(5, Math.max(2, Math.ceil(Math.sqrt(shown * 1.6)))) : 0;
    const rows = cols ? Math.ceil(shown / cols) : 0;
    const w = Math.max(netWidth(net as { name: string }) + 2 * CLOUD_PAD, cols * CLOUD_CELL_W + 2 * CLOUD_PAD);
    const h = 30 + rows * CLOUD_CELL_H + (rows ? CLOUD_PAD + 10 : 0);
    cloudSize.set(id, { w, h, cols });
  }
  // Stack them: the first half above the core (grey first, nearest the
  // core), the rest below.
  // Each cloud goes on the shorter stack, in network order, so the first
  // (grey) is above the core and the stacks come out about the same height.
  const ordered = [...cloudNets].sort((a, b) => byId.get(a)!.order - byId.get(b)!.order);
  const above: string[] = [];
  const below: string[] = [];
  let heightAbove = 0;
  let heightBelow = 0;
  for (const id of ordered) {
    const h = cloudSize.get(id)!.h + CLOUD_GAP;
    if (heightAbove <= heightBelow) {
      above.push(id);
      heightAbove += h;
    } else {
      below.push(id);
      heightBelow += h;
    }
  }
  const middleWidth = Math.max(160, ...ordered.map((id) => cloudSize.get(id)!.w));

  let yUp = -64;
  for (const id of above) {
    const s = cloudSize.get(id)!;
    const top = yUp - s.h;
    placeCloud(id, -s.w / 2, top, s, true);
    yUp = top - CLOUD_GAP;
  }
  let yDown = 64;
  for (const id of below) {
    const s = cloudSize.get(id)!;
    placeCloud(id, -s.w / 2, yDown, s, false);
    yDown += s.h + CLOUD_GAP;
  }

  function placeCloud(id: string, x: number, y: number, s: { w: number; h: number; cols: number }, isAbove: boolean) {
    clouds.push({ id, x, y, w: s.w, h: s.h, above: isAbove, empty: s.cols === 0 });
    visible.add(id);
    side.set(id, 0);
    const members = subtree(id);
    if (collapsed.has(id) && members.length) hiddenCount.set(id, members.length);
    // The pill sits on the edge of the box that faces the core.
    const pillY = isAbove ? y + s.h : y;
    pos.set(id, { x: 0, y: pillY });
    if (collapsed.has(id)) return;
    const gridTop = y + 30;
    members.forEach((m, i) => {
      const col = i % s.cols;
      const row = Math.floor(i / s.cols);
      pos.set(m, {
        x: x + CLOUD_PAD + col * CLOUD_CELL_W + CLOUD_CELL_W / 2,
        y: gridTop + row * CLOUD_CELL_H + CLOUD_CELL_H / 2 + 2,
      });
      visible.add(m);
      inCloud.add(m);
      side.set(m, 0);
    });
  }

  // ---- the two sides
  const hubX = middleWidth / 2 + SIDE_GAP;
  let sideMinY = 0;
  let sideMaxY = 0;
  let maxCol = 0;

  function layoutSide(rootsHere: string[], dir: -1 | 1) {
    const col = new Map<string, number>();
    const ys = new Map<string, number>();
    let cursor = 0;
    function place(id: string, c: number): number {
      visible.add(id);
      side.set(id, dir);
      col.set(id, c);
      const kids = kidsOf(id);
      let y: number;
      if (kids.length === 0 || collapsed.has(id)) {
        if (kids.length && collapsed.has(id)) hiddenCount.set(id, subtree(id).length);
        y = cursor;
        cursor += HUB_ROW;
      } else {
        const kidYs = kids.map((k) => place(k, c + 1));
        y = (kidYs[0] + kidYs[kidYs.length - 1]) / 2;
      }
      ys.set(id, y);
      return y;
    }
    rootsHere.forEach((r, i) => {
      if (i > 0) cursor += HUB_ROW / 2;
      place(r, 0);
    });

    // Line the firewalls up: push each one (with what is behind it, and the
    // network right in front of it) out to the furthest firewall's column.
    const firewalls = [...col.keys()].filter((id) => {
      const n = byId.get(id);
      return n?.type === "device" && n.kind === "firewall";
    });
    const fwCol = Math.max(0, ...firewalls.map((id) => col.get(id)!));
    for (const fw of firewalls) {
      const shift = fwCol - col.get(fw)!;
      if (!shift) continue;
      for (const id of [fw, ...subtree(fw)]) if (col.has(id)) col.set(id, col.get(id)! + shift);
      const front = byId.get(fw)!.parent;
      if (front && col.get(front)! > 0 && kidsOf(front).every((k) => firewalls.includes(k))) {
        col.set(front, col.get(front)! + shift);
      }
    }

    const offset = cursor / 2;
    for (const [id, c] of col) {
      const y = ys.get(id)! - offset + HUB_ROW / 2;
      pos.set(id, { x: dir * (hubX + c * HUB_COLUMN), y });
      sideMinY = Math.min(sideMinY, y);
      sideMaxY = Math.max(sideMaxY, y);
      maxCol = Math.max(maxCol, c);
    }
  }
  layoutSide(leftRoots, -1);
  layoutSide(rightRoots, 1);

  let minX = -hubX - maxCol * HUB_COLUMN - 120;
  let maxX = hubX + maxCol * HUB_COLUMN + 140;
  const minY = Math.min(sideMinY - 30, yUp);
  let maxY = Math.max(sideMaxY + 30, yDown);
  for (const c of clouds) {
    minX = Math.min(minX, c.x - 20);
    maxX = Math.max(maxX, c.x + c.w + 20);
  }

  // ---- parts not joined to the core: a row underneath, side by side
  const islandRowTop = maxY + 70;
  let islandX = minX + 40;
  let rowTop = islandRowTop;
  let rowBottom = islandRowTop;
  let cursor = islandRowTop;
  const wrapWidth = Math.max(1200, maxX - minX);
  function placeIsland(id: string, depth: number, x0: number): { y: number; depth: number } {
    visible.add(id);
    side.set(id, 1);
    const kids = kidsOf(id);
    let y: number;
    let deepest = depth;
    if (kids.length === 0 || collapsed.has(id)) {
      if (kids.length && collapsed.has(id)) hiddenCount.set(id, subtree(id).length);
      y = cursor;
      cursor += HUB_ROW;
    } else {
      const placed = kids.map((k) => placeIsland(k, depth + 1, x0));
      y = (placed[0].y + placed[placed.length - 1].y) / 2;
      deepest = Math.max(...placed.map((p) => p.depth));
    }
    pos.set(id, { x: x0 + depth * HUB_COLUMN * 1.6, y });
    return { y, depth: deepest };
  }
  roots.forEach((r) => {
    if (r.id === core.id) {
      islandTops.push({ island: r.island, y: 0, root: r.id });
      return;
    }
    cursor = rowTop + 40;
    const x0 = islandX + 40;
    const { depth } = placeIsland(r.id, 0, x0);
    islandTops.push({ island: r.island, y: rowTop, root: r.id });
    rowBottom = Math.max(rowBottom, cursor);
    islandX = x0 + depth * HUB_COLUMN * 1.6 + 200;
    maxX = Math.max(maxX, islandX - 60);
    if (islandX - minX > wrapWidth) {
      islandX = minX + 40;
      rowTop = rowBottom + 30;
    }
  });
  if (roots.length > 1) maxY = rowBottom;
  cursor = maxY + HUB_ROW;

  // Anything never reached (should not happen): park it at the end. Nodes
  // inside a folded network are hidden on purpose, not lost: skip them.
  function folded(id: string): boolean {
    let up = byId.get(id)?.parent ?? null;
    const seen = new Set<string>();
    while (up && !seen.has(up)) {
      if (collapsed.has(up)) return true;
      seen.add(up);
      up = byId.get(up)?.parent ?? null;
    }
    return false;
  }
  for (const n of nodes) {
    if (!pos.has(n.id) && !folded(n.id)) {
      pos.set(n.id, { x: minX + 40, y: cursor });
      visible.add(n.id);
      cursor += HUB_ROW;
      maxY = cursor;
    }
  }

  return {
    pos, visible, hiddenCount, childrenOf, islandTops,
    width: maxX - minX, height: maxY - minY,
    clouds, inCloud, side, minX, minY, maxX, maxY,
  };
}

// ---------------------------------------------------------------- area filter

/** The map with the devices of some areas (zones) taken off. Anything that
 * was behind a hidden device hangs off the nearest shown node above it, a
 * network that only held hidden devices goes too, and the root (the core)
 * always stays so the map keeps its middle. Pure. */
export function withoutZones(nodes: MapNode[], hidden: Set<string>, keep: string | null): MapNode[] {
  if (hidden.size === 0) return nodes;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const gone = new Set<string>();
  for (const n of nodes) {
    if (n.type === "device" && hidden.has(n.zone) && n.id !== keep) gone.add(n.id);
  }
  // Networks: drop one when it had devices and every one of them is gone.
  const kids = childrenMap(nodes);
  function hasShown(id: string): boolean {
    return (kids.get(id) ?? []).some((k) => {
      const n = byId.get(k)!;
      if (n.type === "device") return !gone.has(k) || hasShown(k);
      return hasShown(k) || !hadDevices(k);
    });
  }
  function hadDevices(id: string): boolean {
    return (kids.get(id) ?? []).length > 0;
  }
  for (const n of nodes) {
    if (n.type === "network" && hadDevices(n.id) && !hasShown(n.id)) gone.add(n.id);
  }
  const out: MapNode[] = [];
  for (const n of nodes) {
    if (gone.has(n.id)) continue;
    let parent = n.parent;
    while (parent && gone.has(parent)) parent = byId.get(parent)?.parent ?? null;
    out.push(parent === n.parent ? n : { ...n, parent });
  }
  return out;
}
