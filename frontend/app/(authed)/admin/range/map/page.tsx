"use client";

// Live network map of the range: drawn from the Range Inventory's addresses
// (devices are joined when they share an IP network), coloured by the same
// read-only live check as the inventory page, with ForgeRange teams on top.
// Platform admins only, like the inventory: it shows management addresses
// and what is down right now.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import type { RangeMap, RangeStatus } from "@/lib/api/rangeAssets";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import { NetworkMapCanvas } from "@/components/range/map/NetworkMapCanvas";

import { LiveSummary } from "../_components/LiveStatus";

// The backend keeps its answer for a minute, so asking more often than
// that only returns the same answer.
const REFRESH_MS = 60_000;

export default function RangeMapPage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);

  const [map, setMap] = useState<RangeMap | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<RangeStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(false);
  const [statusError, setStatusError] = useState<string | null>(null);

  const loadMap = useCallback(async () => {
    if (!allowed) return;
    try {
      setMap(await api.getRangeMap());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load the map");
    }
  }, [allowed]);

  const loadStatus = useCallback(
    async (refresh = false) => {
      if (!allowed) return;
      setStatusLoading(true);
      try {
        setStatus(await api.getRangeStatus(refresh));
        setStatusError(null);
      } catch (err) {
        setStatusError(err instanceof Error ? err.message : "Live status failed");
      } finally {
        setStatusLoading(false);
      }
    },
    [allowed],
  );

  useEffect(() => {
    void loadMap();
    void loadStatus();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        void loadStatus();
        void loadMap();
      }
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [loadMap, loadStatus]);

  if (!allowed) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        The network map is for platform admins only.
      </div>
    );
  }

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col gap-3 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Network map</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Drawn from the addresses in the{" "}
            <Link href="/admin/range" className="underline">
              Range Inventory
            </Link>
            : devices on the same IP network are joined. Something missing or in the wrong
            place? Fix its addresses there (a /30 link is written like 172.31.101.2/30).
          </p>
        </div>
      </div>

      <LiveSummary
        status={status}
        loading={statusLoading}
        error={statusError}
        onRefresh={() => void loadStatus(true)}
      />

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
      )}

      {map && map.notes.length > 0 && (
        <details className="rounded-md border border-comp-line px-3 py-1.5 text-sm text-comp-text-dim">
          <summary className="cursor-pointer">
            {map.notes.length} thing{map.notes.length === 1 ? "" : "s"} the inventory doesn&apos;t say yet
          </summary>
          <ul className="mt-1 list-disc pl-5">
            {map.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </details>
      )}

      <div className="min-h-0 flex-1">
        {map ? (
          map.nodes.length ? (
            <NetworkMapCanvas map={map} status={status} />
          ) : (
            <p className="text-sm text-muted-foreground">
              The inventory is empty. Import your devices on the Range Inventory page first.
            </p>
          )
        ) : (
          !error && <p className="text-sm text-muted-foreground">Drawing the map…</p>
        )}
      </div>
    </div>
  );
}
