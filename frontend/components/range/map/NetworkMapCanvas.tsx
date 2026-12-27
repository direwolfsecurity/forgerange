"use client";

// The live network map itself: an SVG you can zoom (wheel, + / -, fit) and
// drag around. Hover a node for a quick look, click it for the full
// details on the right, right-click it for its team. Networks fold up with
// the small +/- button next to them.
//
// Colours follow the design rules: no green anywhere (green means
// territory held), the hex shape only for teams, team colours never green,
// chartreuse or amber. "Answering" is cyan, "not answering" red.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Box,
  Cpu,
  HardDrive,
  type LucideIcon,
  Monitor,
  Network,
  Router,
  Server,
  Shield,
  Waypoints,
} from "lucide-react";

import type {
  AssetLive,
  MapDeviceNode,
  MapLink,
  MapNode,
  RangeMap,
  RangeStatus,
} from "@/lib/api/rangeAssets";

import { ancestors, hexPath, hubLayout, netWidth, teamColours, withoutZones } from "./layout";
import { ASSET_ZONES } from "@/lib/api/rangeAssets";
import { ZONE_LABEL } from "@/app/(authed)/admin/range/_components/labels";
import { DetailsPanel, HoverCard, TeamMenu } from "./MapPanels";

const KIND_ICON: Record<string, LucideIcon> = {
  switch: Network,
  router: Router,
  firewall: Shield,
  hypervisor: Server,
  vm: Monitor,
  container: Box,
  pi: Cpu,
  appliance: HardDrive,
  other: Waypoints,
};

const MIN_ZOOM = 0.15;
const ZONES_KEY = "forgerange.map.hiddenZones";
const MAX_ZOOM = 3;

interface View {
  k: number;
  x: number;
  y: number;
}

export type Reach = "up" | "degraded" | "down" | "planned_down" | "not_checked" | "no_address" | "unknown";

export function reachOf(device: MapDeviceNode, live: AssetLive | undefined): Reach {
  if (!live) return "unknown";
  if (live.reach === "down") {
    return device.status === "planned" || device.status === "building" ? "planned_down" : "down";
  }
  return live.reach;
}

const RING: Record<Reach, { stroke: string; dash?: string }> = {
  up: { stroke: "var(--comp-telemetry)" },
  degraded: { stroke: "var(--comp-signal)" },
  down: { stroke: "var(--destructive)" },
  planned_down: { stroke: "var(--comp-text-faint)", dash: "3 3" },
  not_checked: { stroke: "var(--comp-text-faint)", dash: "1 3" },
  no_address: { stroke: "var(--comp-line-strong)" },
  unknown: { stroke: "var(--comp-line-strong)" },
};

function curve(x1: number, y1: number, x2: number, y2: number, vertical = false): string {
  if (vertical) {
    const mid = (y1 + y2) / 2;
    return `M${x1},${y1} C${x1},${mid} ${x2},${mid} ${x2},${y2}`;
  }
  const mid = (x1 + x2) / 2;
  return `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`;
}

/** Half the size of a node, so a line stops at its edge, not its middle. */
function half(n: MapNode): { w: number; h: number } {
  return n.type === "network" ? { w: netWidth(n) / 2, h: 10 } : { w: 14, h: 14 };
}

/** A line from one node to another, leaving and arriving at their edges. */
function linkPath(a: MapNode, pa: { x: number; y: number }, b: MapNode, pb: { x: number; y: number }): string {
  const dx = pb.x - pa.x;
  const dy = pb.y - pa.y;
  const ha = half(a);
  const hb = half(b);
  if (Math.abs(dx) >= Math.abs(dy) * 0.6 || Math.abs(dx) > ha.w + hb.w + 20) {
    const s = dx >= 0 ? 1 : -1;
    return curve(pa.x + s * ha.w, pa.y, pb.x - s * hb.w, pb.y);
  }
  const s = dy >= 0 ? 1 : -1;
  return curve(pa.x, pa.y + s * ha.h, pb.x, pb.y - s * hb.h, true);
}

export function NetworkMapCanvas({
  map,
  status,
}: {
  map: RangeMap;
  status: RangeStatus | null;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 900, h: 600 });
  const [view, setView] = useState<View>({ k: 1, x: 40, y: 40 });
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [hover, setHover] = useState<{ id: string; x: number; y: number } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [menu, setMenu] = useState<{ id: string; x: number; y: number } | null>(null);
  const [teamFocus, setTeamFocus] = useState<string | null>(null);
  const [showMgmt, setShowMgmt] = useState(false);
  // Areas switched off (the Area list of the inventory). Remembered in
  // this browser so the map comes back the way it was left.
  const [hiddenZones, setHiddenZones] = useState<Set<string>>(new Set());
  useEffect(() => {
    try {
      const saved = JSON.parse(window.localStorage.getItem(ZONES_KEY) ?? "[]") as string[];
      if (saved.length) setHiddenZones(new Set(saved));
    } catch {
      // Nothing saved, or storage blocked: show every area.
    }
  }, []);
  const [search, setSearch] = useState("");
  const [searchMiss, setSearchMiss] = useState(false);
  const drag = useRef<{ px: number; py: number; x: number; y: number; moved: boolean } | null>(null);
  // Until someone zooms or drags, the map keeps fitting itself to the box
  // (the box changes size as the page fills in).
  const touched = useRef(false);

  const byId = useMemo(() => new Map<string, MapNode>(map.nodes.map((n) => [n.id, n])), [map]);
  const shownNodes = useMemo(
    () => withoutZones(map.nodes, hiddenZones, map.root),
    [map, hiddenZones],
  );
  const layout = useMemo(() => hubLayout(shownNodes, collapsed), [shownNodes, collapsed]);
  const zoneCounts = useMemo(() => {
    const out = new Map<string, number>();
    for (const n of map.nodes) if (n.type === "device") out.set(n.zone, (out.get(n.zone) ?? 0) + 1);
    return out;
  }, [map]);

  function toggleZone(zone: string) {
    setHiddenZones((old) => {
      const next = new Set(old);
      if (next.has(zone)) next.delete(zone);
      else next.add(zone);
      try {
        window.localStorage.setItem(ZONES_KEY, JSON.stringify([...next]));
      } catch {
        // Storage blocked: the toggle still works for this visit.
      }
      return next;
    });
  }
  const colours = useMemo(() => teamColours(map.teams), [map]);
  const teamById = useMemo(() => new Map(map.teams.map((t) => [t.id, t])), [map]);

  const linksByNode = useMemo(() => {
    const out = new Map<string, MapLink[]>();
    for (const l of map.links) {
      out.set(l.device, [...(out.get(l.device) ?? []), l]);
      out.set(l.network, [...(out.get(l.network) ?? []), l]);
    }
    return out;
  }, [map]);

  const reach = useCallback(
    (id: string): Reach => {
      const n = byId.get(id);
      if (!n || n.type !== "device") return "unknown";
      return reachOf(n, status?.assets[id]);
    },
    [byId, status],
  );

  // A device behind one that is not answering can't be reached either:
  // it is drawn faded, and the hover card says why.
  const blockedBy = useMemo(() => {
    const out = new Map<string, string>();
    for (const n of map.nodes) {
      for (const up of ancestors(n.id, byId)) {
        const a = byId.get(up);
        if (a?.type === "device" && reach(up) === "down") {
          out.set(n.id, a.name);
          break;
        }
      }
    }
    return out;
  }, [map, byId, reach]);

  // Team focus: the team's devices, everything on the way to them, and the
  // networks right next to them stay bright; the rest fades.
  const focusSet = useMemo(() => {
    if (!teamFocus) return null;
    const team = teamById.get(teamFocus);
    if (!team) return null;
    const keep = new Set<string>();
    for (const id of team.devices) {
      keep.add(id);
      for (const up of ancestors(id, byId)) keep.add(up);
      for (const l of linksByNode.get(id) ?? []) if (l.kind === "data") keep.add(l.network);
    }
    return keep;
  }, [teamFocus, teamById, byId, linksByNode]);

  // ------------------------------------------------------------ size + fit
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const fitView = useCallback(
    (floor: number, ceiling: number): View => {
      const w = layout.maxX - layout.minX + 40;
      const h = layout.maxY - layout.minY + 40;
      const k = Math.min(ceiling, Math.max(floor, Math.min(size.w / w, size.h / h)));
      const cx = (layout.minX + layout.maxX) / 2;
      const cy = (layout.minY + layout.maxY) / 2;
      return { k, x: size.w / 2 - cx * k, y: size.h / 2 - cy * k };
    },
    [size, layout],
  );

  const fit = useCallback(() => setView(fitView(MIN_ZOOM, MAX_ZOOM)), [fitView]);

  useEffect(() => {
    if (touched.current || size.w < 100) return;
    // Start with the whole map in view, but never so small the names
    // can't be read.
    setView(fitView(0.3, 1));
  }, [size, fitView]);

  const zoomAt = useCallback((factor: number, px: number, py: number) => {
    touched.current = true;
    setView((v) => {
      const k = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, v.k * factor));
      const f = k / v.k;
      return { k, x: px - (px - v.x) * f, y: py - (py - v.y) * f };
    });
  }, []);

  const centreOn = useCallback(
    (id: string, k?: number) => {
      const p = layout.pos.get(id);
      if (!p) return;
      touched.current = true;
      setView((v) => {
        const kk = k ?? Math.max(v.k, 1);
        return { k: kk, x: size.w / 2 - p.x * kk, y: size.h / 2 - p.y * kk };
      });
    },
    [layout, size],
  );

  // Wheel zoom needs a non-passive listener so the page does not scroll.
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) return;
      if (e.key === "Escape") {
        setMenu(null);
        setSelected(null);
      } else if (e.key === "+" || e.key === "=") zoomAt(1.25, size.w / 2, size.h / 2);
      else if (e.key === "-") zoomAt(0.8, size.w / 2, size.h / 2);
      else if (e.key === "0") fit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [zoomAt, fit, size]);

  // ------------------------------------------------------------ dragging
  function onPointerDown(e: React.PointerEvent) {
    if (e.button !== 0) return;
    drag.current = { px: e.clientX, py: e.clientY, x: view.x, y: view.y, moved: false };
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  }
  function onPointerMove(e: React.PointerEvent) {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.px;
    const dy = e.clientY - d.py;
    if (Math.abs(dx) + Math.abs(dy) > 3) d.moved = true;
    if (d.moved) {
      touched.current = true;
      setView((v) => ({ ...v, x: d.x + dx, y: d.y + dy }));
    }
  }
  function onPointerUp() {
    const d = drag.current;
    drag.current = null;
    if (d && !d.moved) {
      setMenu(null);
    }
  }

  function localPoint(e: React.MouseEvent): { x: number; y: number } {
    const r = wrapRef.current?.getBoundingClientRect();
    return { x: e.clientX - (r?.left ?? 0), y: e.clientY - (r?.top ?? 0) };
  }

  function toggle(id: string) {
    setCollapsed((old) => {
      const next = new Set(old);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function find() {
    const q = search.trim().toLowerCase();
    if (!q) return;
    const hit =
      map.nodes.find((n) => n.name.toLowerCase() === q) ??
      map.nodes.find((n) =>
        [
          n.name,
          n.type === "network" ? `${n.cidr ?? ""} ${n.label ?? ""} vlan ${n.vlan ?? ""}` : n.mgmt_address ?? "",
          ...(linksByNode.get(n.id) ?? []).map((l) => (l.device === n.id ? l.address ?? "" : "")),
        ]
          .join(" ")
          .toLowerCase()
          .includes(q),
      );
    if (!hit) {
      setSearchMiss(true);
      return;
    }
    setSearchMiss(false);
    // A device in a switched-off area: switch the area back on.
    if (hit.type === "device" && hiddenZones.has(hit.zone)) toggleZone(hit.zone);
    // Open any folded network on the way, then go there.
    const ups = ancestors(hit.id, byId);
    setCollapsed((old) => {
      const next = new Set(old);
      for (const u of ups) next.delete(u);
      return next;
    });
    setSelected(hit.id);
    setTimeout(() => centreOn(hit.id, Math.max(view.k, 1.1)), 0);
  }

  // ------------------------------------------------------------ drawing
  const { pos, visible } = layout;
  const k = view.k;
  const showLabels = k >= 0.35;
  const showDetail = k >= 0.85;
  const cloudBoxes = new Set(layout.clouds.filter((c) => !c.empty).map((c) => c.id));

  function opacityOf(id: string): number {
    if (focusSet && !focusSet.has(id)) return 0.18;
    if (blockedBy.has(id)) return 0.45;
    return 1;
  }

  const treeLinks: React.ReactNode[] = [];
  const extraLinks: React.ReactNode[] = [];
  for (const n of shownNodes) {
    if (!n.parent || !visible.has(n.id) || !visible.has(n.parent)) continue;
    // Inside a cloud the box shows who is on the network: no lines.
    if (layout.inCloud.has(n.id)) continue;
    const a = pos.get(n.parent)!;
    const b = pos.get(n.id)!;
    const parentNode = byId.get(n.parent)!;
    const down = (n.type === "device" && reach(n.id) === "down") || (parentNode.type === "device" && reach(parentNode.id) === "down");
    treeLinks.push(
      <path
        key={`t-${n.id}`}
        d={linkPath(parentNode, a, n, b)}
        fill="none"
        stroke={down ? "var(--destructive)" : "var(--comp-line-strong)"}
        strokeWidth={1.4}
        opacity={Math.min(opacityOf(n.id), opacityOf(n.parent))}
      />,
    );
  }
  for (const l of map.links) {
    if (l.tree) continue;
    if (l.kind === "mgmt" && !showMgmt) continue;
    if (!visible.has(l.device) || !visible.has(l.network)) continue;
    const d = pos.get(l.device)!;
    const net = pos.get(l.network)!;
    extraLinks.push(
      <path
        key={`x-${l.device}-${l.network}`}
        d={linkPath(byId.get(l.device)!, d, byId.get(l.network)!, net)}
        fill="none"
        stroke={l.kind === "mgmt" ? "var(--comp-telemetry)" : "var(--comp-text-faint)"}
        strokeWidth={1}
        strokeDasharray={l.kind === "mgmt" ? "2 4" : "5 4"}
        opacity={0.5 * Math.min(opacityOf(l.device), opacityOf(l.network))}
      />,
    );
  }

  const nodeEls: React.ReactNode[] = [];
  for (const n of map.nodes) {
    if (!visible.has(n.id)) continue;
    const p = pos.get(n.id)!;
    const op = opacityOf(n.id);
    const handlers = {
      onPointerEnter: (e: React.PointerEvent) => setHover({ id: n.id, ...localPoint(e) }),
      onPointerMove: (e: React.PointerEvent) => {
        if (!drag.current) setHover({ id: n.id, ...localPoint(e) });
      },
      onPointerLeave: () => setHover((h) => (h?.id === n.id ? null : h)),
      onClick: (e: React.MouseEvent) => {
        e.stopPropagation();
        // Opening the details panel narrows the map: don't jump the view.
        touched.current = true;
        setMenu(null);
        setSelected(n.id);
      },
      onDoubleClick: (e: React.MouseEvent) => {
        e.stopPropagation();
        centreOn(n.id, Math.min(MAX_ZOOM, Math.max(k * 1.6, 1.2)));
      },
      onContextMenu: (e: React.MouseEvent) => {
        e.preventDefault();
        e.stopPropagation();
        setHover(null);
        setMenu({ id: n.id, ...localPoint(e) });
      },
      onPointerDown: (e: React.PointerEvent) => e.stopPropagation(),
    };

    if (n.type === "network") {
      const w = netWidth(n);
      const kids = layout.childrenOf.get(n.id) ?? [];
      const folded = collapsed.has(n.id);
      const isSel = selected === n.id;
      nodeEls.push(
        <g key={n.id} transform={`translate(${p.x},${p.y})`} opacity={op} style={{ cursor: "pointer" }}>
          <g {...handlers}>
            <rect
              x={-w / 2}
              y={-10}
              width={w}
              height={20}
              rx={10}
              fill={n.inside_of ? "var(--comp-base)" : "var(--comp-panel-alt)"}
              stroke={isSel ? "var(--comp-text)" : n.mgmt ? "var(--comp-telemetry)" : "var(--comp-line-strong)"}
              strokeOpacity={n.mgmt && !isSel ? 0.6 : 1}
              strokeDasharray={n.mgmt || n.inside_of ? "4 3" : undefined}
              strokeWidth={isSel ? 2 : 1}
            />
            {showLabels && (
              <text
                x={0}
                y={4}
                textAnchor="middle"
                fontSize={11}
                fontFamily="var(--font-comp-mono), monospace"
                fill={n.members === 0 ? "var(--comp-text-faint)" : "var(--comp-text)"}
                fontStyle={n.inside_of ? "italic" : undefined}
              >
                {n.inside_of ? "inside" : n.name}
              </text>
            )}
            {showDetail && (n.label || n.vlan) && !cloudBoxes.has(n.id) && (
              <text x={0} y={22} textAnchor="middle" fontSize={9} fill="var(--comp-text-dim)">
                {[n.vlan ? `VLAN ${n.vlan}` : null, n.label].filter(Boolean).join(" · ")}
              </text>
            )}
          </g>
          {kids.length > 0 && (
            <g
              transform={`translate(${w / 2 + 9},0)`}
              style={{ cursor: "pointer" }}
              onClick={(e) => {
                e.stopPropagation();
                toggle(n.id);
              }}
              onPointerDown={(e) => e.stopPropagation()}
            >
              <title>{folded ? "Open this network" : "Fold this network up"}</title>
              <circle r={7} fill="var(--comp-panel)" stroke="var(--comp-line-strong)" />
              <text y={3.5} textAnchor="middle" fontSize={10} fill="var(--comp-text-dim)">
                {folded ? "+" : "−"}
              </text>
              {folded && showLabels && (
                <text x={11} y={4} fontSize={10} fill="var(--comp-text-dim)">
                  {layout.hiddenCount.get(n.id) ?? 0} hidden
                </text>
              )}
            </g>
          )}
        </g>,
      );
      continue;
    }

    const Icon = KIND_ICON[n.kind] ?? Waypoints;
    const r = reach(n.id);
    const ring = RING[r];
    const team = n.team_id ? teamById.get(n.team_id) : undefined;
    const colour = team ? colours.get(team.id) : undefined;
    const live = status?.assets[n.id];
    const isSel = selected === n.id;
    const retired = n.status === "retired" || n.status === "not_deployed";
    nodeEls.push(
      <g
        key={n.id}
        transform={`translate(${p.x},${p.y})`}
        opacity={retired ? Math.min(op, 0.4) : op}
        style={{ cursor: "pointer" }}
        {...handlers}
      >
        {isSel && <circle r={19} fill="none" stroke="var(--comp-text)" strokeWidth={1.5} />}
        {colour && focusSet && <circle r={17} fill={colour} opacity={0.25} />}
        <circle r={13} fill="var(--comp-panel)" stroke={ring.stroke} strokeWidth={2.2} strokeDasharray={ring.dash} />
        <Icon x={-7} y={-7} width={14} height={14} color="var(--comp-text)" strokeWidth={1.8} />
        {r === "down" && <circle cx={10} cy={10} r={4} fill="var(--destructive)" />}
        {colour && (
          <path d={hexPath(5.5)} transform="translate(11,-10)" fill={colour} stroke="var(--comp-base)" strokeWidth={1} />
        )}
        {showLabels && (
          <text
            x={0}
            y={-19}
            textAnchor="middle"
            fontSize={12}
            fill="var(--comp-text)"
            textDecoration={n.status === "retired" ? "line-through" : undefined}
          >
            {n.name}
          </text>
        )}
        {showDetail && (
          <text x={0} y={25} textAnchor="middle" fontSize={9.5} fontFamily="var(--font-comp-mono), monospace" fill="var(--comp-text-dim)">
            {[
              n.mgmt_address,
              live?.reach === "up" && live.ms != null ? `${Math.round(live.ms)} ms` : null,
              team ? team.name : null,
            ]
              .filter(Boolean)
              .join(" · ")}
          </text>
        )}
      </g>,
    );
  }

  // Cloud boxes go over the lines (a line to a far cloud slips behind the
  // near ones) and under the nodes.
  const cloudEls = layout.clouds.filter((c) => !c.empty).map((c) => {
    const net = byId.get(c.id);
    const label = net?.type === "network" ? [net.label, net.vlan ? `VLAN ${net.vlan}` : null].filter(Boolean).join(" · ") : "";
    return (
      <g key={`c-${c.id}`} opacity={opacityOf(c.id)}>
        <rect
          x={c.x}
          y={c.y}
          width={c.w}
          height={c.h}
          rx={18}
          fill="var(--comp-panel)"
          stroke="var(--comp-line-strong)"
          strokeDasharray="6 4"
        />
        {showLabels && label && (
          <text
            x={c.x + 14}
            y={c.above ? c.y + 16 : c.y + c.h - 8}
            fontSize={11}
            fontWeight={600}
            letterSpacing={1}
            fill="var(--comp-text-dim)"
          >
            {label.toUpperCase()}
          </text>
        )}
      </g>
    );
  });

  // One heading per group of loose parts, not one per part.
  const islandHeads = layout.islandTops.slice(1).map((t, i, all) => {
    const root = byId.get(t.root);
    const p = pos.get(t.root);
    if (!root || !p) return null;
    const kindOf = (id: string) => {
      const n = byId.get(id);
      return n?.type === "network" && n.mgmt ? "Management networks" : "Not joined to the core in the inventory";
    };
    const what = kindOf(t.root);
    if (i > 0 && kindOf(all[i - 1].root) === what) return null;
    return (
      <text key={`h-${t.root}`} x={p.x - 40} y={p.y - 42} fontSize={11} fill="var(--comp-text-faint)">
        {what}
      </text>
    );
  });

  const hoverNode = hover ? byId.get(hover.id) : undefined;
  const menuNode = menu ? byId.get(menu.id) : undefined;
  const selectedNode = selected ? byId.get(selected) : undefined;

  return (
    <div className="flex h-full min-h-0 gap-3">
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <input
            className={`h-8 w-56 rounded-md border bg-background px-2 text-sm ${searchMiss ? "border-destructive" : "border-input"}`}
            placeholder="Find a device, IP or network…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setSearchMiss(false);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") find();
            }}
            aria-label="Find on the map"
          />
          <div className="flex overflow-hidden rounded-md border border-comp-line">
            <button className="px-2 py-1 hover:bg-comp-panel-alt" onClick={() => zoomAt(0.8, size.w / 2, size.h / 2)} title="Zoom out (-)">
              −
            </button>
            <span className="border-x border-comp-line px-2 py-1 tabular-nums text-comp-text-dim">{Math.round(k * 100)}%</span>
            <button className="px-2 py-1 hover:bg-comp-panel-alt" onClick={() => zoomAt(1.25, size.w / 2, size.h / 2)} title="Zoom in (+)">
              +
            </button>
            <button className="border-l border-comp-line px-2 py-1 hover:bg-comp-panel-alt" onClick={fit} title="Fit the whole map (0)">
              Fit
            </button>
          </div>
          <button
            className="rounded-md border border-comp-line px-2 py-1 hover:bg-comp-panel-alt"
            onClick={() => setCollapsed(new Set(map.nodes.filter((n) => n.type === "network" && n.depth >= 3).map((n) => n.id)))}
            title="Fold every network below the edges"
          >
            Fold all
          </button>
          <button
            className="rounded-md border border-comp-line px-2 py-1 hover:bg-comp-panel-alt"
            onClick={() => setCollapsed(new Set())}
          >
            Open all
          </button>
          <label className="flex items-center gap-1 text-comp-text-dim">
            <input type="checkbox" checked={showMgmt} onChange={(e) => setShowMgmt(e.target.checked)} />
            Management links
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-comp-text-faint">Show:</span>
          {ASSET_ZONES.map((z) => {
            const count = zoneCounts.get(z) ?? 0;
            const on = !hiddenZones.has(z);
            return (
              <label
                key={z}
                className={`flex items-center gap-1 rounded-md border px-2 py-0.5 ${on ? "border-comp-line-strong text-comp-text" : "border-comp-line text-comp-text-faint"} ${count ? "cursor-pointer" : "opacity-50"}`}
                title={z === "core" ? "The core switch always stays: it is the middle of the map" : undefined}
              >
                <input type="checkbox" checked={on} disabled={!count} onChange={() => toggleZone(z)} />
                {ZONE_LABEL[z]}
                <span className="text-comp-text-faint">{count}</span>
              </label>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {map.teams.length > 0 && (
            <div className="flex flex-wrap items-center gap-1">
              <span className="text-comp-text-faint">Team:</span>
              {map.teams.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setTeamFocus((cur) => (cur === t.id ? null : t.id))}
                  className={`flex items-center gap-1 rounded-md border px-2 py-0.5 ${teamFocus === t.id ? "border-comp-text" : "border-comp-line"}`}
                  title={`Show ${t.name}'s gear`}
                >
                  <svg width={12} height={12} viewBox="-6 -6 12 12" aria-hidden>
                    <path d={hexPath(5.5)} fill={colours.get(t.id)} />
                  </svg>
                  {t.name}
                </button>
              ))}
            </div>
          )}
        </div>

        <div
          ref={wrapRef}
          className="relative min-h-0 flex-1 overflow-hidden rounded-md border border-comp-line bg-comp-base select-none"
          onContextMenu={(e) => e.preventDefault()}
        >
          <svg
            width={size.w}
            height={size.h}
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onClick={() => setSelected(null)}
            style={{ cursor: "grab", display: "block" }}
            role="img"
            aria-label="Range network map"
          >
            <g transform={`translate(${view.x},${view.y}) scale(${k})`}>
              {islandHeads}
              {extraLinks}
              {treeLinks}
              {cloudEls}
              {nodeEls}
            </g>
          </svg>

          {hoverNode && hover && !menu && (
            <HoverCard
              node={hoverNode}
              x={hover.x}
              y={hover.y}
              width={size.w}
              live={status?.assets[hoverNode.id]}
              reach={reach(hoverNode.id)}
              links={linksByNode.get(hoverNode.id) ?? []}
              byId={byId}
              team={hoverNode.type === "device" && hoverNode.team_id ? teamById.get(hoverNode.team_id) : undefined}
              blockedBy={blockedBy.get(hoverNode.id)}
              statusOf={(id) => reach(id)}
            />
          )}

          {menuNode && menu && (
            <TeamMenu
              node={menuNode}
              x={menu.x}
              y={menu.y}
              width={size.w}
              height={size.h}
              map={map}
              byId={byId}
              childrenOf={layout.childrenOf}
              colours={colours}
              focused={teamFocus}
              statusOf={(id) => reach(id)}
              onFocus={(id) => {
                setTeamFocus(id);
                setMenu(null);
              }}
              onSelect={(id) => {
                setSelected(id);
                setMenu(null);
                centreOn(id);
              }}
              onClose={() => setMenu(null)}
            />
          )}

          <Legend />
        </div>
      </div>

      {selectedNode && (
        <DetailsPanel
          node={selectedNode}
          live={status?.assets[selectedNode.id]}
          reach={reach(selectedNode.id)}
          links={linksByNode.get(selectedNode.id) ?? []}
          byId={byId}
          team={selectedNode.type === "device" && selectedNode.team_id ? teamById.get(selectedNode.team_id) : undefined}
          teamColour={
            selectedNode.type === "device" && selectedNode.team_id ? colours.get(selectedNode.team_id) : undefined
          }
          childrenOf={layout.childrenOf}
          statusOf={(id) => reach(id)}
          folded={collapsed.has(selectedNode.id)}
          onToggle={() => toggle(selectedNode.id)}
          onSelect={(id) => {
            setSelected(id);
            centreOn(id);
          }}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function Legend() {
  const item = "flex items-center gap-1.5";
  return (
    <div className="pointer-events-none absolute bottom-2 left-2 flex flex-wrap gap-x-3 gap-y-1 rounded-md border border-comp-line bg-comp-panel/90 px-2 py-1 text-[11px] text-comp-text-dim">
      <span className={item}>
        <svg width={12} height={12}><circle cx={6} cy={6} r={4.5} fill="none" stroke="var(--comp-telemetry)" strokeWidth={2} /></svg>
        Answering
      </span>
      <span className={item}>
        <svg width={12} height={12}><circle cx={6} cy={6} r={4.5} fill="none" stroke="var(--destructive)" strokeWidth={2} /></svg>
        Not answering
      </span>
      <span className={item}>
        <svg width={12} height={12}><circle cx={6} cy={6} r={4.5} fill="none" stroke="var(--comp-text-faint)" strokeWidth={2} strokeDasharray="2 2" /></svg>
        Planned / not checked
      </span>
      <span className={item}>
        <svg width={12} height={12} viewBox="-6 -6 12 12"><path d={hexPath(5)} fill="var(--comp-text-dim)" /></svg>
        Team
      </span>
      <span className={item}>
        <svg width={18} height={8}><line x1={0} y1={4} x2={18} y2={4} stroke="var(--comp-telemetry)" strokeDasharray="2 3" /></svg>
        Management
      </span>
      <span>Scroll to zoom · drag to move · right-click for the team</span>
    </div>
  );
}

