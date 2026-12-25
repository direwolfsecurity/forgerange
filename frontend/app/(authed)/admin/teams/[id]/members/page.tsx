"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadTeams, canWriteTeams } from "@/lib/capabilities/teams";
import { canWriteUsers } from "@/lib/capabilities/directory";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import { UserPlus, MoreHorizontal } from "lucide-react";
import { PasswordDialog } from "./_components/PasswordDialog";
import { TeamEquipment } from "./_components/TeamEquipment";
import { EnrollCodes } from "@/components/range/EnrollCodes";

import type { Team, TeamMember, TeamRole, User } from "@/lib/types";

/** The other teams a player would leave by joining this one. */
function teamsToLeave(user: User, teamId: string): string {
  if (user.role !== "player") return "";
  return (user.teams ?? [])
    .filter((t) => t.id !== teamId)
    .map((t) => t.name)
    .join(", ");
}

/* ======================================================
 * Page
 * ====================================================== */

export default function TeamMembersPage() {
  const params = useParams();
  const teamId = params.id as string;

  const { capabilities } = useAppShell();
  const canRead = canReadTeams(capabilities);
  const canWrite = canWriteTeams(capabilities);
  const canWriteLogins = canWriteUsers(capabilities);
  // A teacher (players:reset) can change a PLAYER's password, nobody else's.
  const canSetPassword = (m: TeamMember) =>
    canWriteLogins || (capabilities.includes("players:reset") && m.user.role === "player");

  /* --------------------------------------------------
   * State
   * -------------------------------------------------- */

  const [team, setTeam] = useState<Team | null>(null);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<TeamRole[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // dialogs
  const [addOpen, setAddOpen] = useState(false);
  const [confirmMoveOpen, setConfirmMoveOpen] = useState(false);
  const [changeRoleOpen, setChangeRoleOpen] = useState(false);
  const [removeOpen, setRemoveOpen] = useState(false);

  // selection state
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedRoleId, setSelectedRoleId] = useState<number | "">("");
  const [userToMove, setUserToMove] = useState<User | null>(null);
  const [memberToEdit, setMemberToEdit] = useState<TeamMember | null>(null);
  const [memberToRemove, setMemberToRemove] = useState<TeamMember | null>(null);
  const [passwordFor, setPasswordFor] = useState<TeamMember | null>(null);

  /* --------------------------------------------------
   * Load core data
   * -------------------------------------------------- */

  async function load() {
    if (!canRead) return;

    setLoading(true);
    setError(null);

    try {
      const [teamData, memberData] = await Promise.all([
        api.getTeam(teamId),
        api.listTeamMembers(teamId),
      ]);

      setTeam(teamData);
      setMembers(memberData ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load team data"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [teamId, canRead]);

  /* --------------------------------------------------
   * Load dialog dependencies
   * -------------------------------------------------- */

  useEffect(() => {
    if (!addOpen) return;

    api
      .listUsers()
      .then((data) => setUsers(data ?? []))
      .catch(() => setError("Failed to load users"));

    api
      .listTeamRoles()
      .then((data) => setRoles(data ?? []))
      .catch(() => setError("Failed to load team roles"));
  }, [addOpen]);

  /* --------------------------------------------------
   * Guards
   * -------------------------------------------------- */

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view team members.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading members…
      </div>
    );
  }

  /* --------------------------------------------------
   * Handlers
   * -------------------------------------------------- */

  // move: a player leaves their old team in the same step.
  async function handleAdd(user: User, move = false) {
    setSaving(true);
    setError(null);

    try {
      await api.addTeamMember(teamId, {
        user_id: user.id,
        team_role_id: selectedRoleId === "" ? null : selectedRoleId,
        move,
      });

      setAddOpen(false);
      setConfirmMoveOpen(false);
      setSelectedUserId("");
      setSelectedRoleId("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Add failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleRoleUpdate() {
    if (!memberToEdit) return;

    setSaving(true);
    setError(null);

    try {
      await api.updateTeamMember(memberToEdit.team_id, memberToEdit.id, {
        team_role_id: selectedRoleId === "" ? null : selectedRoleId,
      });
      setChangeRoleOpen(false);
      setMemberToEdit(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Role update failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleRemove() {
    if (!memberToRemove) return;

    setSaving(true);
    setError(null);

    try {
      await api.removeTeamMember(
        memberToRemove.team_id,
        memberToRemove.id
      );
      setRemoveOpen(false);
      setMemberToRemove(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Remove failed");
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Members</h1>
          <p className="text-sm text-muted-foreground">
            Team: {team?.name}
          </p>
        </div>

        <Button disabled={!canWrite} onClick={() => setAddOpen(true)}>
          <UserPlus className="w-4 h-4 mr-1" />
          Add Member
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {/* Members table */}
      <div className="rounded-md border overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Username (handle)</TableHead>
              <TableHead>Role</TableHead>
              {canWrite && <TableHead className="w-[40px]" />}
            </TableRow>
          </TableHeader>
          <TableBody>
            {members.map((m) => (
              <TableRow key={m.id}>
                <TableCell className="font-medium">
                  {m.user.username}
                  {m.user.role === "player" && (m.other_teams?.length ?? 0) > 0 && (
                    <p className="text-xs font-normal text-amber-500">
                      Also on {m.other_teams?.join(", ")}. A player should be on one team: remove them from the
                      other.
                    </p>
                  )}
                </TableCell>
                <TableCell>{m.team_role?.name ?? "—"}</TableCell>
                {canWrite && (
                  <TableCell>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button size="icon" variant="ghost" aria-label={`Actions for ${m.user.username}`}>
                          <MoreHorizontal className="w-4 h-4" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem
                          onClick={() => {
                            setMemberToEdit(m);
                            setSelectedRoleId(m.team_role_id ?? "");
                            setChangeRoleOpen(true);
                          }}
                        >
                          Change role
                        </DropdownMenuItem>
                        {canSetPassword(m) && (
                          <DropdownMenuItem onClick={() => setPasswordFor(m)}>Change password</DropdownMenuItem>
                        )}
                        <DropdownMenuItem
                          className="text-red-600"
                          onClick={() => {
                            setMemberToRemove(m);
                            setRemoveOpen(true);
                          }}
                        >
                          Remove from team
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                )}
              </TableRow>
            ))}

            {members.length === 0 && (
              <TableRow>
                <TableCell
                  colSpan={4}
                  className="py-6 text-center text-sm text-muted-foreground"
                >
                  No members assigned.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {/* =======================
          Add Member Dialog
          ======================= */}
      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Add Team Member</DialogTitle>
          </DialogHeader>

          <div className="space-y-4 py-2">
            <div className="space-y-1">
              <Label>User</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(e.target.value)}
                disabled={saving}
              >
                <option value="">Select user…</option>
                {users.filter((u) => !members.some((m) => m.user_id === u.id)).map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.username}
                    {teamsToLeave(u, teamId) ? ` (on ${teamsToLeave(u, teamId)})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Team Role (optional)</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={selectedRoleId}
                onChange={(e) =>
                  setSelectedRoleId(
                    e.target.value ? Number(e.target.value) : ""
                  )
                }
                disabled={saving}
              >
                <option value="">No role</option>
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setAddOpen(false)}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button
              disabled={!selectedUserId || saving}
              onClick={() => {
                const user = users.find(
                  (u) => u.id === selectedUserId
                );
                if (!user) return;

                if (teamsToLeave(user, teamId)) {
                  setUserToMove(user);
                  setConfirmMoveOpen(true);
                } else {
                  void handleAdd(user);
                }
              }}
            >
              Add Member
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* =======================
          Move Confirmation
          ======================= */}
      <Dialog
        open={confirmMoveOpen}
        onOpenChange={setConfirmMoveOpen}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Move player to this team?</DialogTitle>
          </DialogHeader>

          <div className="py-3 text-sm">
            <p>
              <strong>{userToMove?.username}</strong> is currently on{" "}
              <strong>{userToMove ? teamsToLeave(userToMove, teamId) : ""}</strong>
              .
            </p>
            <p className="mt-2">
              They will be moved to <strong>{team?.name}</strong>.
            </p>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setConfirmMoveOpen(false)}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button
              onClick={() => userToMove && handleAdd(userToMove, true)}
              disabled={saving}
            >
              Move
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* =======================
          Change Role Dialog
          ======================= */}
      <Dialog
        open={changeRoleOpen}
        onOpenChange={setChangeRoleOpen}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Change Team Role</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2 text-sm">
            <div>
              User:{" "}
              <strong>{memberToEdit?.user.username}</strong>
            </div>

            <div className="space-y-1">
              <Label>Role</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={selectedRoleId}
                onChange={(e) =>
                  setSelectedRoleId(
                    e.target.value ? Number(e.target.value) : ""
                  )
                }
                disabled={saving}
              >
                <option value="">No role</option>
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setChangeRoleOpen(false)}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button disabled={saving} onClick={handleRoleUpdate}>
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* =======================
          Remove Confirmation
          ======================= */}
      <Dialog open={removeOpen} onOpenChange={setRemoveOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Remove team member?</DialogTitle>
          </DialogHeader>

          <div className="py-3 text-sm">
            Remove{" "}
            <strong>{memberToRemove?.user.username}</strong>{" "}
            from this team?
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setRemoveOpen(false)}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={handleRemove}
              disabled={saving}
            >
              Remove
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {passwordFor && <PasswordDialog member={passwordFor} onClose={() => setPasswordFor(null)} />}
      {teamId && <TeamEquipment teamId={teamId} canWrite={canWrite} />}
      {teamId && <EnrollCodes teamId={teamId} canWrite={canWrite} />}
    </div>
  );
}
