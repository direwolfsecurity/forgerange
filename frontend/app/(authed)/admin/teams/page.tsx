"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadTeams, canWriteTeams } from "@/lib/capabilities/teams";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Team, Organization } from "@/lib/types";
import { Plus, Edit2, Trash2, Download } from "lucide-react";
import { saveTextFile } from "@/lib/api/teamEquipment";
import Link from "next/link";

/* ======================================================
 * Types
 * ====================================================== */

type DialogMode = "create" | "edit";

/* ======================================================
 * Page
 * ====================================================== */

export default function AdminTeamsPage() {
  const { capabilities } = useAppShell();

  const canRead = canReadTeams(capabilities);
  const canWrite = canWriteTeams(capabilities);
  const isPlatformAdmin =
    capabilities.includes("*") || capabilities.includes("platform:admin");

  const [teams, setTeams] = useState<Team[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [dialogMode, setDialogMode] = useState<DialogMode>("create");
  const [activeTeam, setActiveTeam] = useState<Team | null>(null);

  const [name, setName] = useState("");
  const [color, setColor] = useState("");
  const [orgId, setOrgId] = useState<string>("");

  /* --------------------------------------------------
   * Load Teams
   * -------------------------------------------------- */

  async function load() {
    if (!canRead) return;

    setLoading(true);
    setError(null);

    try {
      const data = await api.listTeams();
      setTeams(data ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load teams"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [canRead]);

  /* --------------------------------------------------
   * Load Orgs (Platform Admin Only)
   * -------------------------------------------------- */

  useEffect(() => {
    if (!isPlatformAdmin) return;

    api
      .listOrgs()
      .then((data) => setOrgs(data ?? []))
      .catch(() => setError("Failed to load organizations"));
  }, [isPlatformAdmin]);

  /* --------------------------------------------------
   * Dialog helpers
   * -------------------------------------------------- */

  function openCreate() {
    setDialogMode("create");
    setActiveTeam(null);
    setName("");
    setColor("");
    setOrgId("");
    setDialogOpen(true);
  }

  function openEdit(team: Team) {
    setDialogMode("edit");
    setActiveTeam(team);
    setName(team.name);
    setColor(team.color ?? "");
    setDialogOpen(true);
  }

  /* --------------------------------------------------
   * Save / Delete
   * -------------------------------------------------- */

  async function handleSave() {
    if (!canWrite || !name.trim()) return;

    if (dialogMode === "create" && isPlatformAdmin && !orgId) {
      setError("Organization is required");
      return;
    }

    setSaving(true);
    setError(null);

    try {
      if (dialogMode === "create") {
        await api.createTeam({
          name: name.trim(),
          color: color.trim() || null,
          ...(isPlatformAdmin ? { org_id: orgId } : {}),
        });
      }

      if (dialogMode === "edit" && activeTeam) {
        await api.updateTeam(activeTeam.id, {
          name: name.trim(),
          color: color.trim() || null,
        });
      }

      setDialogOpen(false);
      setActiveTeam(null);
      await load();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Save failed"
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(team: Team) {
    if (!isPlatformAdmin) return;

    if (!confirm(`Delete team "${team.name}"? This cannot be undone.`)) {
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await api.deleteTeam(team.id);
      await load();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Delete failed"
      );
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view teams.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading teams…
      </div>
    );
  }

  // rangeplay's /etc/direwolf-ansible/teams.csv (team,seat), built from
  // the equipment on each team. Copy it to the Oxidized server.
  async function downloadTeamsCsv() {
    setError(null);
    try {
      saveTextFile((await api.downloadTeamsCsv()) ?? "", "teams.csv");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed");
    }
  }

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Teams</h1>
          <p className="text-sm text-muted-foreground">
            Manage teams within your organization.
          </p>
        </div>

        <div className="flex gap-2">
          <Button variant="outline" disabled={!canWrite} onClick={() => void downloadTeamsCsv()}>
            <Download className="w-4 h-4 mr-1" />
            teams.csv for rangeplay
          </Button>
          <Button disabled={!canWrite} onClick={openCreate}>
            <Plus className="w-4 h-4 mr-1" />
            Create Team
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {/* Table */}
      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Name</th>
              <th className="px-3 py-2 text-left">Color</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {teams.map((team) => (
              <tr key={team.id} className="border-t hover:bg-muted/30">
                <td className="px-3 py-2 font-medium">
                  <Link
                    href={`/admin/teams/${team.id}/members`}
                    className="hover:underline"
                  >
                    {team.name}
                  </Link>
                </td>

                <td className="px-3 py-2 text-muted-foreground">
                  {team.color ?? "—"}
                </td>
                <td className="px-3 py-2 text-right">
                  <div className="flex justify-end gap-2">
                    <Button
                      size="icon"
                      variant="ghost"
                      disabled={!canWrite}
                      onClick={() => openEdit(team)}
                    >
                      <Edit2 className="w-4 h-4" />
                    </Button>

                    <Button
                      size="icon"
                      variant="ghost"
                      disabled={!isPlatformAdmin}
                      onClick={() => handleDelete(team)}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </td>
              </tr>
            ))}

            {teams.length === 0 && (
              <tr>
                <td
                  colSpan={3}
                  className="px-3 py-4 text-center text-muted-foreground"
                >
                  No teams found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Dialog */}
      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>
              {dialogMode === "create" ? "Create Team" : "Edit Team"}
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Name</Label>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={saving}
              />
            </div>

            <div className="space-y-1">
              <Label>Color</Label>
              <Input
                value={color}
                onChange={(e) => setColor(e.target.value)}
                placeholder="#3b82f6"
                disabled={saving}
              />
            </div>

            {isPlatformAdmin && dialogMode === "create" && (
              <div className="space-y-1">
                <Label>Organization</Label>
                <select
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={orgId}
                  onChange={(e) => setOrgId(e.target.value)}
                  disabled={saving}
                >
                  <option value="">Select organization…</option>
                  {orgs.map((org) => (
                    <option key={org.id} value={org.id}>
                      {org.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setDialogOpen(false)}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button
              onClick={handleSave}
              disabled={saving || !name.trim()}
            >
              {saving ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
