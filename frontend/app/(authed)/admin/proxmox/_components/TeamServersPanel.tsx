"use client";

// The teams' own Proxmox servers, from the Range Inventory. "Check permissions"
// reads one and shows how it differs from lockdown. It changes nothing.
// "One login" lets the team's students sign in to it through ForgeRange.

import { useCallback, useEffect, useState } from "react";
import { ClipboardCheck, KeyRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { TeamServer } from "@/lib/api/teamProxmox";
import { OneLoginDialog } from "./OneLoginDialog";
import { PermissionsCheckDialog } from "./PermissionsCheckDialog";

export function TeamServersPanel({ refresh, onSetUp }: { refresh: number; onSetUp: (server: TeamServer) => void }) {
  const [servers, setServers] = useState<TeamServer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState<TeamServer | null>(null);

  const [signin, setSignin] = useState<TeamServer | null>(null);

  const load = useCallback(() => {
    api
      .listTeamServers()
      .then(setServers)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the team servers"));
  }, []);

  useEffect(load, [load, refresh]);

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        The teams&apos; own Proxmox servers, from the Range Inventory. Checking one shows who can log in, what they
        may do and where its VMs are connected, next to what lockdown expects. The check changes nothing. Lock down is the
        next step in it, and lists every change first.
      </p>
      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
      )}
      <div className="rounded-md border overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Server</th>
              <th className="px-3 py-2 text-left">Address</th>
              <th className="px-3 py-2 text-left">Team</th>
              <th className="px-3 py-2 text-left">Saved login</th>
              <th className="px-3 py-2 text-left">One login</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {servers?.map((s) => (
              <tr key={s.asset_id} className="border-t">
                <td className="px-3 py-2">{s.name}</td>
                <td className="px-3 py-2 text-muted-foreground">{s.address ?? "none in the inventory"}</td>
                <td className="px-3 py-2">{s.team_name ?? <span className="text-muted-foreground">no team</span>}</td>
                <td className="px-3 py-2 text-muted-foreground">{s.saved_login ?? "none, asks for root"}</td>
                <td className="px-3 py-2 text-muted-foreground">{s.one_login ? "on" : "off"}</td>
                <td className="px-3 py-2 text-right whitespace-nowrap space-x-2">
                  {!s.saved_login && (
                    <Button size="sm" disabled={!s.address} onClick={() => onSetUp(s)}>
                      Set up…
                    </Button>
                  )}
                  <Button size="sm" variant="outline" disabled={!s.address} onClick={() => setSignin(s)}>
                    <KeyRound className="w-4 h-4 mr-1" />
                    One login…
                  </Button>
                  <Button size="sm" variant="outline" disabled={!s.address} onClick={() => setChecking(s)}>
                    <ClipboardCheck className="w-4 h-4 mr-1" />
                    Check permissions
                  </Button>
                </td>
              </tr>
            ))}
            {(!servers || servers.length === 0) && !error && (
              <tr>
                <td colSpan={6} className="px-3 py-4 text-center text-muted-foreground">
                  {servers ? "No team servers yet. Add server, at the top, sets one up." : "Loading…"}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {checking && <PermissionsCheckDialog server={checking} onClose={() => setChecking(null)} />}
      {signin && (
        <OneLoginDialog
          server={signin}
          onClose={(changed) => {
            setSignin(null);
            if (changed) load();
          }}
        />
      )}
    </div>
  );
}
