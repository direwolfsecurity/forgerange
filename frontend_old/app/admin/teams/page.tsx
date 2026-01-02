// app/admin/teams/page.tsx
"use client";

import {
  useEffect,
  useMemo,
  useState,
  type CSSProperties,
} from "react";
import { useRouter } from "next/navigation";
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

import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";

// --------------------------------------------------
// Types
// --------------------------------------------------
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

// --------------------------------------------------
// MAIN PAGE
// --------------------------------------------------
export default function TeamsPage() {
  const router = useRouter();

  const [teams, setTeams] = useState<Team[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [editTeam, setEditTeam] = useState<Team | null>(null);

  // Load both lists
  async function loadAll(): Promise<void> {
    setLoading(true);
    setError(null);

    try {
      const [teamData, orgData] = await Promise.all([
        api.listTeams(),
        api.listOrgs(),
      ]);
      setTeams((teamData ?? []) as Team[]);
      setOrgs((orgData ?? []) as Organization[]);
    } catch (err: unknown) {
      console.error("Load error:", err);
      setError(err instanceof Error ? err.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  // Lookup map
  const orgById = useMemo(() => {
    const map: Record<string, Organization> = {};
    for (const org of orgs) map[org.id] = org;
    return map;
  }, [orgs]);

  // --------------------------------------------------
  // CREATE TEAM
  // --------------------------------------------------
  async function handleCreateTeam(payload: {
    name: string;
    org_id: string | null;
    color?: string | null;
    logoFile?: File | null;
  }): Promise<void> {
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
    } catch (err: unknown) {
      console.error("Create failed:", err);
      setError(err instanceof Error ? err.message : "Failed to create team");
    } finally {
      setSaving(false);
    }
  }

  // --------------------------------------------------
  // UPDATE TEAM
  // --------------------------------------------------
  async function handleUpdateTeam(
    id: string,
    payload: {
      name: string;
      org_id: string | null;
      color?: string | null;
      logoFile?: File | null;
    }
  ): Promise<void> {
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
    } catch (err: unknown) {
      console.error("Update failed:", err);
      setError(err instanceof Error ? err.message : "Failed to update team");
    } finally {
      setSaving(false);
    }
  }

  // --------------------------------------------------
  // DELETE TEAM
  // --------------------------------------------------
  async function handleDeleteTeam(team: Team): Promise<void> {
    if (!confirm(`Delete team "${team.name}"?`)) return;

    try {
      await api.deleteTeam(team.id);
      await loadAll();
    } catch (err: unknown) {
      console.error("Delete failed:", err);
      setError(err instanceof Error ? err.message : "Failed to delete team");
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

      {/* TEAM GRID */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        {teams.map((team) => {
          const org = team.org_id ? orgById[team.org_id] : null;
          const teamColor = team.color || "#1c89ff";

          const hexStyle = {
            "--team-color": teamColor,
          } as CSSProperties;

          return (
            <div
              key={team.id}
              className="relative overflow-hidden rounded-xl border border-purple-500/40 bg-slate-950/80 p-4 flex flex-col gap-3 shadow-fr-soft"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="fr-hex-wrap fr-team-glow w-20 h-20" style={hexStyle}>
                  <div className="fr-hex w-full h-full bg-gradient-to-br from-fr-orange to-fr-blue flex items-center justify-center border border-fr-border shadow-fr-soft">
                    {team.logo_url ? (
                      // eslint-disable-next-line @next/next/no-img-element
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
                  {/* Quick edit */}
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => setEditTeam(team)}
                    className="text-slate-100 hover:bg-purple-500/20"
                    title="Quick Edit"
                  >
                    <Edit2 className="w-4 h-4" />
                  </Button>

                  {/* Manage full */}
                  <Button
                    size="icon"
                    variant="ghost"
                    className="text-blue-300 hover:text-blue-100 hover:bg-blue-500/20"
                    onClick={() => router.push(`/admin/teams/${team.id}`)}
                    title="Manage Team"
                  >
                    <Users className="w-4 h-4" />
                  </Button>

                  {/* Delete */}
                  <Button
                    size="icon"
                    variant="ghost"
                    className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                    title="Delete Team"
                    onClick={() => void handleDeleteTeam(team)}
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                </div>
              </div>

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
        onSubmit={(payload) => handleCreateTeam(payload)}
        saving={saving}
      />

      {/* EDIT DIALOG */}
      <TeamDialog
        open={!!editTeam}
        onOpenChange={(isOpen) => setEditTeam(isOpen ? editTeam : null)}
        title={editTeam ? `Edit: ${editTeam.name}` : "Edit Team"}
        initial={editTeam ?? undefined}
        orgs={orgs}
        onSubmit={(payload) =>
          editTeam ? handleUpdateTeam(editTeam.id, payload) : Promise.resolve()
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
  }) => Promise<void>;
  initial?: Team;
  saving?: boolean;
};

const teamFormSchema = z.object({
  name: z.string().min(1, "Team name is required"),
  org_id: z.string().min(1),
  color: z.string().min(1),
  logoFile: z.any().nullable().optional(),
});

type TeamFormValues = z.infer<typeof teamFormSchema>;

function TeamDialog({
  open,
  onOpenChange,
  title,
  orgs,
  onSubmit,
  initial,
  saving,
}: TeamDialogProps) {
  const form = useForm<TeamFormValues>({
    resolver: zodResolver(teamFormSchema),
    defaultValues: {
      name: initial?.name ?? "",
      org_id: initial?.org_id ?? "none",
      color: initial?.color ?? "#1c89ff",
      logoFile: null,
    },
  });

  const {
    register,
    handleSubmit,
    setValue,
    watch,
    reset,
    formState: { errors },
  } = form;

  const selectedOrgId = watch("org_id");

  useEffect(() => {
    reset({
      name: initial?.name ?? "",
      org_id: initial?.org_id ?? "none",
      color: initial?.color ?? "#1c89ff",
      logoFile: null,
    });
  }, [initial, open, reset]);

  const handleSave = async (values: TeamFormValues): Promise<void> => {
    const payload = {
      name: values.name.trim(),
      org_id: values.org_id === "none" ? null : values.org_id,
      color: values.color,
      logoFile: (values.logoFile as File | null | undefined) ?? null,
    };

    await onSubmit(payload);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-slate-950 border border-purple-500/40">
        <DialogHeader>
          <DialogTitle className="text-purple-200">{title}</DialogTitle>
        </DialogHeader>

        <form onSubmit={handleSubmit(handleSave)} className="space-y-3 py-2">
          {/* NAME */}
          <div>
            <label className="text-xs text-slate-300">Team Name</label>
            <Input
              {...register("name")}
              disabled={!!saving}
              className="bg-black/40 border-purple-500/40 text-slate-100"
            />
            {errors.name && (
              <p className="text-xs text-red-300 mt-1">
                {errors.name.message as string}
              </p>
            )}
          </div>

          {/* ORG */}
          <div>
            <label className="text-xs text-slate-300">Organization</label>
            <Select
              value={selectedOrgId}
              onValueChange={(v) =>
                setValue("org_id", v, { shouldValidate: true })
              }
            >
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100">
                {selectedOrgId === "none"
                  ? "No organization"
                  : orgs.find((o) => o.id === selectedOrgId)?.name ??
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
            {errors.org_id && (
              <p className="text-xs text-red-300 mt-1">
                {errors.org_id.message as string}
              </p>
            )}
          </div>

          {/* COLOR */}
          <div>
            <label className="text-xs text-slate-300">Team Color</label>
            <input
              type="color"
              {...register("color")}
              disabled={!!saving}
              className="h-8 w-16 rounded bg-black/40 border-purple-500/40 cursor-pointer"
            />
            {errors.color && (
              <p className="text-xs text-red-300 mt-1">
                {errors.color.message as string}
              </p>
            )}
          </div>

          {/* LOGO UPLOAD */}
          <div>
            <label className="text-xs text-slate-300">Logo (optional)</label>
            <Input
              type="file"
              accept="image/*"
              disabled={!!saving}
              className="bg-black/40 border-purple-500/40 text-slate-100"
              onChange={(e) => {
                const file = e.target.files?.[0] ?? null;
                setValue("logoFile", file);
              }}
            />
            {initial?.logo_url && !watch("logoFile") && (
              <div className="flex items-center gap-2 mt-2">
                <span className="text-xs text-slate-400">Current logo:</span>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={initial.logo_url}
                  alt="Current logo"
                  className="w-10 h-10 object-cover rounded border border-fr-border"
                />
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              disabled={!!saving}
              className="border-slate-500/40 text-slate-200"
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>

            <Button
              type="submit"
              disabled={!!saving}
              className="bg-purple-600 hover:bg-purple-500 text-white"
            >
              {saving ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
