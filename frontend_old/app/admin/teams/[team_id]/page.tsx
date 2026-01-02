// app/admin/teams/[team_id]/page.tsx
"use client";

import {
  useEffect,
  useMemo,
  useState,
  useCallback,
  type CSSProperties,
} from "react";
import { useParams } from "next/navigation";
import Link from "next/link";

import { api } from "@/lib/api";
import type {
  Organization,
  Team,
  TeamRole,
  TeamMember,
  User,
} from "@/lib/types";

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
  // LOAD ALL
  // ---------------------------------------------------------------
  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const [teamsData, orgData, roleData, memberData, userData] =
        await Promise.all([
          api.listTeams(),
          api.listOrgs(),
          api.listTeamRoles(),
          api.listTeamMembers(teamId),
          api.listUsers(),
        ]);

      const t = (teamsData ?? []).find((item: Team) => item.id === teamId) ?? null;

      setTeam(t);
      setOrgs(orgData ?? []);
      setRoles(roleData ?? []);
      setMembers(memberData ?? []);
      setUsers(userData ?? []);
    } catch (err: unknown) {
      console.error("Load failure:", err);
      setError(
        err instanceof Error ? err.message : "Failed to load team data"
      );
    } finally {
      setLoading(false);
    }
  }, [teamId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // ---------------------------------------------------------------
  // Derived Org
  // ---------------------------------------------------------------
  const org = useMemo(() => {
    if (!team?.org_id) return null;
    return orgs.find((o) => o.id === team.org_id) ?? null;
  }, [team, orgs]);

  // ---------------------------------------------------------------
  // Eligible users = same org + not already on this team
  // ---------------------------------------------------------------
  const eligibleUsers = useMemo(() => {
    if (!team?.org_id) return [];
    return users.filter(
      (u) => u.org_id === team.org_id && !members.some((m) => m.user_id === u.id)
    );
  }, [users, team, members]);

  // ===================================================================
  // ADD MEMBER
  // ===================================================================
  const handleAddMember = useCallback(async () => {
    if (newMemberUserId === "none") return;

    setSaving(true);
    setError(null);

    try {
      await api.addTeamMember(teamId, {
        user_id: newMemberUserId,
        team_role_id: newMemberRoleId ?? null,
      });

      setAddMemberOpen(false);
      setNewMemberUserId("none");
      setNewMemberRoleId(null);
      await loadAll();
    } catch (err: unknown) {
      console.error("Add member failed:", err);
      setError(
        err instanceof Error ? err.message : "Failed to add team member"
      );
    } finally {
      setSaving(false);
    }
  }, [teamId, newMemberUserId, newMemberRoleId, loadAll]);

  // ===================================================================
  // CHANGE MEMBER ROLE
  // ===================================================================
  const handleChangeMemberRole = useCallback(
    async (member: TeamMember, roleId: number | null) => {
      setSaving(true);
      setError(null);

      try {
        await api.updateTeamMember(teamId, member.id, {
          team_role_id: roleId ?? null,
        });
        await loadAll();
      } catch (err: unknown) {
        console.error("Update role failed:", err);
        setError(
          err instanceof Error ? err.message : "Failed to update member role"
        );
      } finally {
        setSaving(false);
      }
    },
    [teamId, loadAll]
  );

  // ===================================================================
  // REMOVE MEMBER
  // ===================================================================
  const handleRemoveMember = useCallback(
    async (member: TeamMember) => {
      if (
        !confirm(
          `Remove ${member.user?.username ?? "Unknown user"} from this team?`
        )
      ) {
        return;
      }

      setSaving(true);
      setError(null);

      try {
        await api.deleteTeamMember(teamId, member.id);
        await loadAll();
      } catch (err: unknown) {
        console.error("Remove member failed:", err);
        setError(
          err instanceof Error ? err.message : "Failed to remove member"
        );
      } finally {
        setSaving(false);
      }
    },
    [teamId, loadAll]
  );

  // ===================================================================
  // LOADING STATE
  // ===================================================================
  if (loading || !team) {
    return (
      <div className="p-8 text-fr-text-muted">
        Loading team admin interface…
      </div>
    );
  }

  const teamColor = team.color || "#1c89ff";
  const teamStyle: CSSProperties = { "--team-color": teamColor } as CSSProperties;

  // ===================================================================
  // RENDER
  // ===================================================================
  return (
    <div className="p-8 space-y-6">
      {/* Back Button */}
      <Link
        href="/admin/teams"
        className="inline-flex items-center gap-2 text-fr-text-muted hover:text-fr-blue transition"
      >
        <ArrowLeft className="w-4 h-4" />
        Back to Teams
      </Link>

      {/* Team Header */}
      <div className="flex items-center gap-6">
        <div className="fr-hex-wrap fr-team-glow w-24 h-24" style={teamStyle}>
          <div className="fr-hex bg-fr-bg-alt border border-fr-border overflow-hidden flex items-center justify-center">
            {team.logo_url ? (
              // eslint-disable-next-line @next/next/no-img-element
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

      {/* Error */}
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
              const fallbackUser: User = {
                id: "unknown",
                username: "Unknown User",
                email: null,
                role: "player",
                org_id: team.org_id,
                team_id: null,
                avatar_variant: "hexcell",
                avatar_color: teamColor,
              };

              const u: User = member.user ?? fallbackUser;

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
                        variant={u.avatar_variant ?? "hexcell"}
                        accentColor={u.avatar_color ?? teamColor}
                        className="w-8 h-8"
                      />
                      <span className="text-fr-text">{u.username}</span>
                    </div>
                  </td>

                  {/* ROLE SELECT */}
                  <td className="px-4 py-2">
                    <Select
                      value={
                        member.team_role?.id
                          ? String(member.team_role.id)
                          : "none"
                      }
                      onValueChange={(v) =>
                        void handleChangeMemberRole(
                          member,
                          v === "none" ? null : Number(v)
                        )
                      }
                    >
                      <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100 text-xs h-8 w-[180px]">
                        {member.team_role?.name ?? "No role"}
                      </SelectTrigger>

                      <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100 text-xs">
                        <SelectItem value="none">No role</SelectItem>
                        {roles.map((r) => (
                          <SelectItem key={r.id} value={String(r.id)}>
                            {r.name}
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
                      onClick={() => void handleRemoveMember(member)}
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
                <td colSpan={3} className="text-center py-4 text-fr-text-muted">
                  No members yet.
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
              disabled={saving}
            >
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100">
                {newMemberUserId === "none"
                  ? "Select user"
                  : users.find((u) => u.id === newMemberUserId)?.username ??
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
              disabled={saving}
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
