"use client";

// The teams' own Proxmox servers, from the Range Inventory. "Check permissions"
// reads one and shows how it differs from lockdown. It changes nothing.

import { useEffect, useState } from "react";
import { ClipboardCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { TeamServer } from "@/lib/api/teamProxmox";
import { PermissionsCheckDialog } from "./PermissionsCheckDialog";

export function TeamServersPanel() {
  const [servers, setServers] = useState<TeamServer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState<TeamServer | null>(null);

  useEffect(() => {
    api
      .listTeamServers()
      .then(setServers)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the team servers"));
  }, []);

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
                <td className="px-3 py-2 text-right">
                  <Button size="sm" variant="outline" disabled={!s.address} onClick={() => setChecking(s)}>
                    <ClipboardCheck className="w-4 h-4 mr-1" />
                    Check permissions
                  </Button>
                </td>
              </tr>
            ))}
            {(!servers || servers.length === 0) && !error && (
              <tr>
                <td colSpan={5} className="px-3 py-4 text-center text-muted-foreground">
                  {servers ? "No team Proxmox servers in the Range Inventory yet." : "Loading…"}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {checking && <PermissionsCheckDialog server={checking} onClose={() => setChecking(null)} />}
    </div>
  );
}
