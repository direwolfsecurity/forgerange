"use client";

// The range's own servers (practice, grey, red, and the backup server): one
// login for platform admins. Students never get in to these.

import { useCallback, useEffect, useState } from "react";
import { KeyRound, LogIn } from "lucide-react";

import { OpenAsInstructor } from "@/components/range/OpenAsInstructor";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { BackupServerInfo } from "@/lib/api/practiceServers";
import type { StaffServer } from "@/lib/api/teamProxmox";
import { ROLE_LABEL } from "@/lib/proxmox/roles";
import type { ProxmoxNode } from "@/lib/types";
import { OneLoginDialog } from "./OneLoginDialog";

const kindOf = (s: StaffServer) => (s.role === "backup" ? "backup" : "staff");

/** nodes and backup: the list is read again when they change. */
export function StaffServersPanel({ nodes, backup }: { nodes: ProxmoxNode[]; backup: BackupServerInfo | null }) {
  const [servers, setServers] = useState<StaffServer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [signin, setSignin] = useState<StaffServer | null>(null);
  const [opening, setOpening] = useState<StaffServer | null>(null);

  const load = useCallback(() => {
    api
      .listStaffServers()
      .then((rows) => {
        setServers(rows);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the servers"));
  }, []);

  useEffect(load, [load, nodes, backup]);

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Open the practice, grey and red servers and the backup server with your ForgeRange login. Only platform admins
        can. Turn on One login once for each server.
      </p>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="rounded-md border overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Server</th>
              <th className="px-3 py-2 text-left">For</th>
              <th className="px-3 py-2 text-left">One login</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {servers?.map((s) => (
              <tr key={s.id} className="border-t">
                <td className="px-3 py-2">
                  <div>{s.name}</div>
                  <div className="text-xs text-muted-foreground">{s.address ?? "No address"}</div>
                </td>
                <td className="px-3 py-2">{s.role === "backup" ? "Backups" : ROLE_LABEL[s.role]}</td>
                <td className="px-3 py-2">{s.one_login ? "On" : "Off"}</td>
                <td className="px-3 py-2 text-right space-x-2 whitespace-nowrap">
                  {s.one_login && s.asset_id && (
                    <Button size="sm" onClick={() => setOpening(s)}>
                      <LogIn className="w-4 h-4 mr-1" />
                      Open as instructor
                    </Button>
                  )}
                  <Button size="sm" variant="outline" disabled={!s.address} onClick={() => setSignin(s)}>
                    <KeyRound className="w-4 h-4 mr-1" />
                    One login…
                  </Button>
                </td>
              </tr>
            ))}
            {!servers?.length && !error && (
              <tr>
                <td colSpan={4} className="px-3 py-4 text-center text-muted-foreground">
                  {servers ? "None yet. They show up here once they are added." : "Loading…"}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {opening?.asset_id && (
        <OpenAsInstructor
          assetId={opening.asset_id}
          name={opening.name}
          kind={kindOf(opening)}
          onClose={() => setOpening(null)}
        />
      )}
      {signin && (
        <OneLoginDialog
          server={signin}
          kind={kindOf(signin)}
          turn={{
            on: (body) => api.turnOnStaffLogin(signin.id, body),
            off: (body) => api.turnOffStaffLogin(signin.id, body),
          }}
          onClose={(changed) => {
            setSignin(null);
            if (changed) load();
          }}
        />
      )}
    </div>
  );
}
