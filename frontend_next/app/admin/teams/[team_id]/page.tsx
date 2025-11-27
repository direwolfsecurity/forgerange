// app/admin/teams/[team_id]/page.tsx
"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";

import { Button } from "@/components/ui/button";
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
import { ForgeIdenticon } from "@/components/forge-identicons";

import { ArrowLeft, UserPlus, Trash2, Users } from "lucide-react";

// ---------------------------------------------------------------
// Types (aligned with backend)
// ---------------------------------------------------------------
type Organization = { id: string; name: string };

type TeamRole = {
  id: number;
  name: string;
  description?: string | null;
};

type Team = {
  id: string;
  name: string;
  org_id: string | null;
  color?: string | null;
  logo_url?: string | null;
};

type User = {
  id: string;
  username: string;
  email: string | null;
  org_id: string | null;
  avatar_variant?: "hexcell" | "packetstorm" | null;
  avatar_color?: string | null;
};

type TeamMember = {
  id: string;
  team_id: string;
  user_id: string;
  team_role_id?: number | null;

  // Backend relationships:
  user?: User | null;
  team_role?: TeamRole | null;
};

// ===================================================================
// MAIN PAGE
// ===================================================================
export default function TeamAdminPage() {
  const params = useParams();
  const teamId = params.team_id as string;

  const [team, setTeam] = useState<Team | null>(null);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [roles, setRoles] = useState<TeamRole[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [users, setUsers] = useState<User[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [addMemberOpen, setAddMemberOpen] = useState(false);
  const [newMemberUserId, setNewMemberUserId] = useState<string | "none">(
    "none"
  );
  const [newMemberRoleId, setNewMemberRoleId] = useState<number | null>(null);

  // ---------------------------------------------------------------
  // Load all data for this team
  // ---------------------------------------------------------------
  async function loadAll() {
    setLoading(true);
    setError(null);

    try {
      const [teamsData, orgData, roleData, memberData, userData] =
        await Promise.all([
          api.listTeams(),
          api.listOrgs(),
          api.listTeamRoles(), // global roles
          api.listTeamMembers(teamId),
          api.listUsers(),
        ]);

      setTeam(teamsData.find((t: Team) => t.id === teamId) || null);
      setOrgs(orgData || []);
      setRoles(roleData || []);
      setMembers(memberData || []);
      setUsers(userData || []);
    } catch (err: any) {
      console.error("Load failure:", err);
      setError(err?.message || "Failed to load team data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, [teamId]);

  const org = useMemo(
    () => (team?.org_id ? orgs.find((o) => o.id === team.org_id) || null : null),
    [team, orgs]
  );

  // ---------------------------------------------------------------
  // Eligible users = same org + not already on THIS team
  // ---------------------------------------------------------------
  const eligibleUsers = useMemo(() => {
    if (!team?.org_id) return [];

    return users.filter(
      (u) => u.org_id === team.org_id && !members.some((m) => m.user_id === u.id)
    );
  }, [users, team, members]);

  // ============================================================
  // ADD MEMBER
  // ============================================================
  async function handleAddMember() {
    if (newMemberUserId === "none") return;

    setSaving(true);
    setError(null);

    try {
      await api.addTeamMember(teamId, {
        user_id: newMemberUserId,
        team_role_id: newMemberRoleId || undefined,
      });

      setAddMemberOpen(false);
      setNewMemberUserId("none");
      setNewMemberRoleId(null);
      await loadAll();
    } catch (err: any) {
      console.error("Add member failed:", err);
      setError(err?.message || "Failed to add member");
    } finally {
      setSaving(false);
    }
  }

  // ============================================================
  // UPDATE MEMBER ROLE
  // ============================================================
  async function handleChangeMemberRole(
    member: TeamMember,
    roleId: number | null
  ) {
    setSaving(true);
    setError(null);

    try {
      await api.updateTeamMember(teamId, String(member.id), {
        team_role_id: roleId ?? null,
      });
      await loadAll();
    } catch (err: any) {
      console.error("Update role failed:", err);
      setError(err?.message || "Failed to update member role");
    } finally {
      setSaving(false);
    }
  }

  // ============================================================
  // REMOVE MEMBER
  // ============================================================
  async function handleRemoveMember(member: TeamMember) {
    if (!confirm(`Remove ${member.user?.username ?? "Unknown user"} from this team?`))
      return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteTeamMember(teamId, String(member.id));
      await loadAll();
    } catch (err: any) {
      console.error("Remove member failed:", err);
      setError(err?.message || "Failed to remove member");
    } finally {
      setSaving(false);
    }
  }

  if (loading || !team) {
    return (
      <div className="p-8 text-fr-text-muted">
        Loading team admin interface…
      </div>
    );
  }

  const teamColor = team.color || "#1c89ff";

  // ===================================================================
  // RENDER
  // ===================================================================
  return (
    <div className="p-8 space-y-6">
      {/* BACK BUTTON */}
      <Link
        href="/admin/teams"
        className="inline-flex items-center gap-2 text-fr-text-muted hover:text-fr-blue transition"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Teams
      </Link>

      {/* TEAM HEADER */}
      <div className="flex items-center gap-6">
        <div
          className="fr-hex-wrap fr-team-glow w-24 h-24"
          style={{ ["--team-color" as any]: teamColor }}
        >
          <div className="fr-hex bg-fr-bg-alt border border-fr-border overflow-hidden flex items-center justify-center">
            {team.logo_url ? (
              <img
                src={team.logo_url}
                alt={`${team.name} logo`}
                className="w-full h-full object-cover"
              />
            ) : (
              <Users className="w-10 h-10 text-fr-text-muted" />
            )}
          </div>
        </div>

        <div>
          <h1 className="text-3xl font-bold text-fr-text">{team.name}</h1>
          {org && (
            <div className="text-sm text-fr-text-muted mt-1">
              Organization: <span className="text-fr-blue">{org.name}</span>
            </div>
          )}
        </div>
      </div>

      {/* ERROR */}
      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-900/40 px-3 py-2 text-red-100">
          {error}
        </div>
      )}

      {/* MEMBERS LIST */}
      <div className="bg-fr-card border border-fr-border rounded-xl shadow-fr-soft overflow-hidden">
        <div className="border-b border-fr-border px-4 py-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-fr-text">Team Members</h2>
          <Button
            className="fr-btn fr-btn-brand fr-btn-solid"
            onClick={() => setAddMemberOpen(true)}
          >
            <UserPlus className="w-4 h-4 mr-1" />
            Add Member
          </Button>
        </div>

        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs uppercase tracking-wide text-fr-text-muted border-b border-fr-border">
              <th className="px-4 py-2 text-left">User</th>
              <th className="px-4 py-2 text-left">Role</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {members.map((member) => {
              const u: User =
                member.user ??
                ({
                  id: "unknown",
                  username: "Unknown User",
                  email: null,
                  org_id: team.org_id,
                  avatar_variant: "hexcell",
                  avatar_color: teamColor,
                } as User);

              const r = member.team_role;

              return (
                <tr
                  key={member.id}
                  className="border-b border-fr-border/60 hover:bg-fr-bg-alt/40 transition"
                >
                  {/* USER */}
                  <td className="px-4 py-2">
                    <div className="flex items-center gap-2">
                      <ForgeIdenticon
                        seed={u.id}
                        variant={u.avatar_variant || "hexcell"}
                        accentColor={u.avatar_color || teamColor}
                        className="w-8 h-8"
                      />
                      <span className="text-fr-text">{u.username}</span>
                    </div>
                  </td>

                  {/* ROLE SELECT */}
                  <td className="px-4 py-2">
                    <Select
                      value={r?.id ? String(r.id) : "none"}
                      onValueChange={(v) =>
                        handleChangeMemberRole(
                          member,
                          v === "none" ? null : Number(v)
                        )
                      }
                    >
                      <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100 text-xs h-8 w-[180px]">
                        {r ? r.name : "No role"}
                      </SelectTrigger>

                      <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100 text-xs">
                        <SelectItem value="none">No role</SelectItem>
                        {roles.map((role) => (
                          <SelectItem key={role.id} value={String(role.id)}>
                            {role.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </td>

                  {/* ACTIONS */}
                  <td className="px-4 py-2 text-right">
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => handleRemoveMember(member)}
                      className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </td>
                </tr>
              );
            })}

            {members.length === 0 && (
              <tr>
                <td colSpan={3} className="text-center text-fr-text-muted py-4">
                  No members. Add the first one.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* ADD MEMBER DIALOG */}
      <AddMemberDialog
        open={addMemberOpen}
        onOpenChange={setAddMemberOpen}
        users={eligibleUsers}
        roles={roles}
        saving={saving}
        onSubmit={handleAddMember}
        newMemberUserId={newMemberUserId}
        setNewMemberUserId={setNewMemberUserId}
        newMemberRoleId={newMemberRoleId}
        setNewMemberRoleId={setNewMemberRoleId}
      />
    </div>
  );
}

// ===================================================================
// ADD MEMBER DIALOG
// ===================================================================
type AddMemberDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  users: User[];
  roles: TeamRole[];
  saving: boolean;
  onSubmit: () => void;

  newMemberUserId: string | "none";
  setNewMemberUserId: (v: string | "none") => void;

  newMemberRoleId: number | null;
  setNewMemberRoleId: (v: number | null) => void;
};

function AddMemberDialog({
  open,
  onOpenChange,
  users,
  roles,
  saving,
  onSubmit,
  newMemberUserId,
  setNewMemberUserId,
  newMemberRoleId,
  setNewMemberRoleId,
}: AddMemberDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-fr-card border border-fr-border">
        <DialogHeader>
          <DialogTitle className="text-fr-blue">Add Team Member</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          {/* USER SELECT */}
          <div>
            <label className="text-xs text-fr-text-muted">User</label>
            <Select
              value={newMemberUserId}
              onValueChange={(v) => setNewMemberUserId(v as string)}
            >
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100">
                {newMemberUserId === "none"
                  ? "Select user"
                  : users.find((u) => u.id === newMemberUserId)?.username ||
                    "Select user"}
              </SelectTrigger>

              <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100">
                <SelectItem value="none">Select user</SelectItem>
                {users.map((u) => (
                  <SelectItem key={u.id} value={u.id}>
                    {u.username}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* ROLE SELECT */}
          <div>
            <label className="text-xs text-fr-text-muted">Role (optional)</label>
            <Select
              value={newMemberRoleId ? String(newMemberRoleId) : "none"}
              onValueChange={(v) =>
                setNewMemberRoleId(v === "none" ? null : Number(v))
              }
            >
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100">
                {newMemberRoleId
                  ? roles.find((r) => r.id === newMemberRoleId)?.name
                  : "No role"}
              </SelectTrigger>

              <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100">
                <SelectItem value="none">No role</SelectItem>
                {roles.map((r) => (
                  <SelectItem key={r.id} value={String(r.id)}>
                    {r.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={saving}
            className="border-fr-border text-fr-text hover:bg-fr-bg-alt/40"
          >
            Cancel
          </Button>

          <Button
            onClick={onSubmit}
            disabled={saving}
            className="fr-btn fr-btn-brand fr-btn-solid"
          >
            {saving ? "Adding…" : "Add Member"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
