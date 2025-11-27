// app/admin/teams/page.tsx
"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
} from "@/components/ui/select";

import { Plus, Edit2, Trash2, Image as ImageIcon, Users } from "lucide-react";

// -------------------------------
// Types – align with backend
// -------------------------------
type Organization = {
  id: string;
  name: string;
};

type Team = {
  id: string;
  name: string;
  org_id: string | null;
  created_at?: string;
  logo_url?: string | null;
  color?: string | null;
};

// ===================================================================
// MAIN PAGE
// ===================================================================
export default function TeamsPage() {
  const [teams, setTeams] = useState<Team[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [editTeam, setEditTeam] = useState<Team | null>(null);

  // Load data
  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [teamData, orgData] = await Promise.all([
        api.listTeams(),
        api.listOrgs(),
      ]);
      setTeams(teamData || []);
      setOrgs(orgData || []);
    } catch (err: any) {
      console.error("Failed to load teams/orgs:", err);
      setError(err?.message || "Failed to load data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  const orgById = useMemo(() => {
    const m: Record<string, Organization> = {};
    for (const o of orgs) m[o.id] = o;
    return m;
  }, [orgs]);

  // Create / Update / Delete TEAM
  async function handleCreateTeam(payload: {
    name: string;
    org_id: string | null;
    color?: string | null;
    logoFile?: File | null;
  }) {
    setSaving(true);
    setError(null);
    try {
      const created = await api.createTeam({
        name: payload.name,
        org_id: payload.org_id,
        color: payload.color,
      });

      if (payload.logoFile) {
        await api.uploadTeamLogo(created.id, payload.logoFile);
      }

      setCreateOpen(false);
      await loadAll();
    } catch (err: any) {
      console.error("Create team failed:", err);
      setError(err?.message || "Failed to create team");
    } finally {
      setSaving(false);
    }
  }

  async function handleUpdateTeam(
    id: string,
    payload: {
      name: string;
      org_id: string | null;
      color?: string | null;
      logoFile?: File | null;
    }
  ) {
    setSaving(true);
    setError(null);
    try {
      await api.updateTeam(id, {
        name: payload.name,
        org_id: payload.org_id,
        color: payload.color,
      });

      if (payload.logoFile) {
        await api.uploadTeamLogo(id, payload.logoFile);
      }

      setEditTeam(null);
      await loadAll();
    } catch (err: any) {
      console.error("Update team failed:", err);
      setError(err?.message || "Failed to update team");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteTeam(team: Team) {
    if (!confirm(`Delete team "${team.name}"?`)) return;
    setError(null);
    try {
      await api.deleteTeam(team.id);
      await loadAll();
    } catch (err: any) {
      console.error("Delete team failed:", err);
      setError(err?.message || "Failed to delete team");
    }
  }

  if (loading) {
    return (
      <div className="p-8 text-sm text-slate-300">
        Loading teams and organizations…
      </div>
    );
  }

  return (
    <div className="p-8 space-y-4">
      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-purple-200">Teams</h1>
          <p className="text-sm text-slate-400">
            Manage range teams, their organizations, colors, and logos.
          </p>
        </div>

        <Button
          className="gap-2 bg-purple-600 hover:bg-purple-500 text-white"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4" />
          Create Team
        </Button>
      </div>

      {/* ERROR */}
      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-900/40 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      )}

      {/* TEAMS GRID */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {teams.map((team) => {
          const org = team.org_id ? orgById[team.org_id] : null;
          const teamColor = team.color || "#1c89ff";

          return (
            <div
              key={team.id}
              className="relative overflow-hidden rounded-xl border border-purple-500/40 bg-slate-950/80 p-4 flex flex-col gap-3 shadow-fr-soft"
            >
              {/* HEX + GLOW */}
              <div className="flex items-start justify-between gap-3">
                <div
                  className="fr-hex-wrap fr-team-glow w-20 h-20"
                  style={{ ["--team-color" as any]: teamColor }}
                >
                  <div className="fr-hex w-full h-full bg-gradient-to-br from-fr-orange to-fr-blue flex items-center justify-center border border-fr-border shadow-fr-soft">
                    {team.logo_url ? (
                      <img
                        src={team.logo_url}
                        alt={`${team.name} logo`}
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <ImageIcon className="w-8 h-8 text-fr-text-muted" />
                    )}
                  </div>
                </div>



                <div className="flex flex-col items-end gap-1">
                  {/* Quick Edit (modal) */}
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => setEditTeam(team)}
                    className="text-slate-100 hover:bg-purple-500/20"
                    title="Quick Edit"
                  >
                    <Edit2 className="w-4 h-4" />
                  </Button>

                    {/* Full Team Management Page */}
                    <Button
                      size="icon"
                      variant="ghost"
                      className="text-blue-300 hover:text-blue-100 hover:bg-blue-500/20"
                      title="Manage Team"
                      onClick={() => {
                        // Navigate to the full management page
                        window.location.href = `/admin/teams/${team.id}`;
                  }}
                  >
                    <Users className="w-4 h-4" />
                    </Button>

                    {/* Delete */}
                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => handleDeleteTeam(team)}
                        className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                        title="Delete Team"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                </div>

              </div>

              {/* TEXT */}
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-purple-100">
                    {team.name}
                  </h2>

                  {org && (
                    <span
                      className="text-[11px] px-2 py-0.5 rounded-full border"
                      style={{
                        backgroundColor: `${teamColor}20`,
                        borderColor: `${teamColor}80`,
                        color: teamColor,
                      }}
                    >
                      {org.name}
                    </span>
                  )}
                </div>

                <div className="text-[11px] text-slate-400">
                  {team.created_at
                    ? `Created ${new Date(team.created_at).toLocaleString()}`
                    : "Created date unknown"}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* CREATE DIALOG */}
      <TeamDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Create Team"
        orgs={orgs}
        onSubmit={handleCreateTeam}
        saving={saving}
      />

      {/* EDIT DIALOG */}
      <TeamDialog
        open={!!editTeam}
        onOpenChange={(isOpen) => setEditTeam(isOpen ? editTeam : null)}
        title={editTeam ? `Edit: ${editTeam.name}` : "Edit Team"}
        initial={editTeam ?? undefined}
        orgs={orgs}
        onSubmit={(data) =>
          editTeam ? handleUpdateTeam(editTeam.id, data) : Promise.resolve()
        }
        saving={saving}
      />
    </div>
  );
}

// ===================================================================
// TEAM DIALOG
// ===================================================================
type TeamDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  orgs: Organization[];
  onSubmit: (data: {
    name: string;
    org_id: string | null;
    color?: string | null;
    logoFile?: File | null;
  }) => void | Promise<void>;
  initial?: Team;
  saving?: boolean;
};

function TeamDialog({
  open,
  onOpenChange,
  title,
  orgs,
  onSubmit,
  initial,
  saving,
}: TeamDialogProps) {
  const [name, setName] = useState(initial?.name || "");
  const [orgId, setOrgId] = useState<string | "none">(
    initial?.org_id || "none"
  );
  const [color, setColor] = useState(initial?.color || "#1c89ff");
  const [logoFile, setLogoFile] = useState<File | null>(null);

  useEffect(() => {
    if (initial) {
      setName(initial.name || "");
      setOrgId(initial.org_id || "none");
      setColor(initial.color || "#1c89ff");
      setLogoFile(null);
    } else {
      setName("");
      setOrgId("none");
      setColor("#1c89ff");
      setLogoFile(null);
    }
  }, [initial, open]);

  const handleSave = async () => {
    if (!name.trim()) return;

    await onSubmit({
      name: name.trim(),
      org_id: orgId === "none" ? null : orgId,
      color,
      logoFile,
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-slate-950 border border-purple-500/40">
        <DialogHeader>
          <DialogTitle className="text-purple-200">{title}</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          {/* NAME */}
          <div>
            <label className="text-xs text-slate-300">Team Name</label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              placeholder="Team name"
            />
          </div>

          {/* ORG */}
          <div>
            <label className="text-xs text-slate-300">Organization</label>
            <Select value={orgId} onValueChange={(v) => setOrgId(v as string)}>
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100">
                {orgId === "none"
                  ? "No organization"
                  : orgs.find((o) => o.id === orgId)?.name ||
                    "Select organization"}
              </SelectTrigger>

              <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100">
                <SelectItem value="none">No organization</SelectItem>
                {orgs.map((org) => (
                  <SelectItem key={org.id} value={org.id}>
                    {org.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* COLOR PICKER */}
          <div>
            <label className="text-xs text-slate-300">Team Color</label>
            <input
              type="color"
              value={color}
              onChange={(e) => setColor(e.target.value)}
              className="h-8 w-16 rounded bg-black/40 border-purple-500/40 cursor-pointer"
            />
          </div>

          {/* LOGO UPLOAD */}
          <div>
            <label className="text-xs text-slate-300">Logo (optional)</label>
            <Input
              type="file"
              accept="image/*"
              className="bg-black/40 border-purple-500/40 text-slate-100"
              onChange={(e) => setLogoFile(e.target.files?.[0] || null)}
            />

            {initial?.logo_url && !logoFile && (
              <div className="mt-2 flex items-center gap-2">
                <span className="text-[11px] text-slate-400">Current logo:</span>
                <div className="fr-hex w-10 h-10 overflow-hidden border border-fr-border">
                  <img
                    src={initial.logo_url}
                    alt="Current logo"
                    className="w-full h-full object-cover"
                  />
                </div>
              </div>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={!!saving}
            className="border-slate-500/40 text-slate-200"
          >
            Cancel
          </Button>
          <Button
            onClick={handleSave}
            disabled={!!saving}
            className="bg-purple-600 hover:bg-purple-500 text-white"
          >
            {saving ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
