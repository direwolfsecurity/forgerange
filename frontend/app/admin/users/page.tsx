"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";

import type { User, Organization, Team } from "@/lib/types";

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

import { Plus, Edit2, Trash2, KeyRound } from "lucide-react";

// ===================================================================
// SHARED DIALOG PAYLOAD
// ===================================================================

type UserDialogPayload = {
  username: string;
  password?: string;       // optional for edit
  role: string;
  org_id: string | null;
};

// ===================================================================
// USERS ADMIN PAGE
// ===================================================================

export default function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [teams, setTeams] = useState<Team[]>([]); // reserved
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState<User | null>(null);

  // -------------------------------------------------------------
  // LOAD ALL DATA
  // -------------------------------------------------------------
  async function loadAll(): Promise<void> {
    try {
      setLoading(true);
      setError(null);

      const [userData, orgData, teamData] = await Promise.all([
        api.listUsers(),
        api.listOrgs(),
        api.listTeams(),
      ]);

      setUsers(userData ?? []);
      setOrgs(orgData ?? []);
      setTeams(teamData ?? []);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to load users";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  // -------------------------------------------------------------
  // CREATE USER
  // -------------------------------------------------------------
  async function handleCreateUser(payload: UserDialogPayload): Promise<void> {
    setSaving(true);
    setError(null);

    try {
      const body = {
        username: payload.username,
        password: payload.password ?? "",
        role: payload.role,
        org_id: payload.org_id,
      };

      await api.createUser(body);
      setCreateOpen(false);
      await loadAll();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to create user";
      setError(msg);
    } finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------------
  // UPDATE USER
  // -------------------------------------------------------------
  async function handleUpdateUser(
    userId: string,
    payload: UserDialogPayload,
  ): Promise<void> {
    setSaving(true);
    setError(null);

    try {
      const body = {
        username: payload.username || undefined,
        role: payload.role || undefined,
        org_id: payload.org_id,
        // NOTE: no password here — edit mode does not include password
      };

      await api.updateUser(userId, body);
      setEditUser(null);
      await loadAll();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to update user";
      setError(msg);
    } finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------------
  // DELETE USER
  // -------------------------------------------------------------
  async function handleDeleteUser(user: User): Promise<void> {
    if (!confirm(`Delete user "${user.username}"?`)) return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteUser(user.id);
      await loadAll();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to delete user";
      setError(msg);
    } finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------------
  // RESET PASSWORD
  // -------------------------------------------------------------
  async function handleResetPassword(userId: string): Promise<void> {
    const newPass = prompt("Enter new temporary password:");
    if (!newPass) return;

    setSaving(true);
    setError(null);

    try {
      await api.resetUserPassword(userId, newPass);
      alert("Password reset OK");
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to reset password";
      setError(msg);
    } finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------------
  // RENDER LOADING
  // -------------------------------------------------------------
  if (loading) {
    return (
      <div className="p-8 text-fr-text-muted text-sm">
        Loading users…
      </div>
    );
  }

  // -------------------------------------------------------------
  // PAGE RENDER
  // -------------------------------------------------------------
  return (
    <div className="p-8 space-y-6">
      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fr-blue">Users</h1>
          <p className="text-sm text-fr-text-muted">
            Manage user accounts, roles, and organizations.
          </p>
        </div>

        <Button
          className="fr-btn fr-btn-brand fr-btn-solid"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4 mr-1" /> New User
        </Button>
      </div>

      {/* ERROR */}
      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-900/40 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      )}

      {/* USERS TABLE */}
      <div className="border border-fr-border rounded-xl bg-fr-card shadow-fr-soft overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-fr-border">
            <tr className="text-xs uppercase tracking-wide text-fr-text-muted">
              <th className="px-4 py-2 text-left">Username</th>
              <th className="px-4 py-2 text-left">Email</th>
              <th className="px-4 py-2 text-left">Role</th>
              <th className="px-4 py-2 text-left">Organization</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {users.map((u) => (
              <tr
                key={u.id}
                className="border-b border-fr-border/60 hover:bg-fr-bg-alt/40 transition"
              >
                <td className="px-4 py-2 text-fr-text">{u.username}</td>
                <td className="px-4 py-2 text-fr-text-muted">
                  {u.email ?? "—"}
                </td>
                <td className="px-4 py-2 text-fr-text-muted">{u.role}</td>
                <td className="px-4 py-2 text-fr-text-muted">
                  {orgs.find((o) => o.id === u.org_id)?.name ?? "—"}
                </td>

                <td className="px-4 py-2 text-right flex justify-end gap-3">
                  {/* EDIT */}
                  <Button
                    size="icon"
                    variant="ghost"
                    className="text-blue-300 hover:text-blue-100 hover:bg-blue-500/20"
                    title="Edit User"
                    onClick={() => setEditUser(u)}
                  >
                    <Edit2 className="w-4 h-4" />
                  </Button>

                    {/* Reset Password */}
                    <Button
                      size="icon"
                      variant="ghost"
                      className="text-yellow-300 hover:text-yellow-100 hover:bg-yellow-500/20"
                      title="Reset Password"
                      onClick={() => void handleResetPassword(u.id)}
                    >
                      <KeyRound className="w-4 h-4" />
                    </Button>

                    {/* Delete */}
                    <Button
                      size="icon"
                      variant="ghost"
                      className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                      title="Delete User"
                      onClick={() => void handleDeleteUser(u)}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>

                  </td>
              </tr>
            ))}

            {users.length === 0 && (
              <tr>
                <td colSpan={5} className="text-center text-fr-text-muted py-4">
                  No users found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* CREATE USER */}
      <UserDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Create User"
        orgs={orgs}
        saving={saving}
        onSubmit={handleCreateUser}
      />

      {/* EDIT USER */}
      <UserDialog
        open={!!editUser}
        onOpenChange={(o) => setEditUser(o ? editUser : null)}
        title={editUser ? `Edit: ${editUser.username}` : "Edit User"}
        initial={editUser ?? undefined}
        orgs={orgs}
        saving={saving}
        onSubmit={(data) => {
          if (!editUser) return;
          return handleUpdateUser(editUser.id, data);
        }}
      />
    </div>
  );
}

// ===================================================================
// USER DIALOG
// ===================================================================

type UserDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  orgs: Organization[];
  saving: boolean;
  initial?: User;
  onSubmit: (data: UserDialogPayload) => void | Promise<void>;
};

function UserDialog({
  open,
  onOpenChange,
  title,
  orgs,
  saving,
  initial,
  onSubmit,
}: UserDialogProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("player");
  const [orgId, setOrgId] = useState<string | "none">("none");

  // -------------------------------------------------------------
  // STABLE RESET FUNCTION (fixes React effect warning)
  // -------------------------------------------------------------
useEffect(() => {
  /* eslint-disable react-hooks/set-state-in-effect */

  if (initial) {
    setUsername(initial.username);
    setPassword("");
    setRole(initial.role);
    setOrgId(initial.org_id ?? "none");
  } else {
    setUsername("");
    setPassword("");
    setRole("player");
    setOrgId("none");
  }

  /* eslint-enable react-hooks/set-state-in-effect */
}, [initial, open]);



  // -------------------------------------------------------------
  // SAVE HANDLER
  // -------------------------------------------------------------
  async function handleSave() {
    const payload: UserDialogPayload = {
      username,
      role,
      org_id: orgId === "none" ? null : orgId,
    };

    if (!initial) {
      payload.password = password;
    }

    await onSubmit(payload);
  }

  // -------------------------------------------------------------
  // RENDER DIALOG
  // -------------------------------------------------------------
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-fr-card border border-fr-border">
        <DialogHeader>
          <DialogTitle className="text-fr-blue">{title}</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          {/* USERNAME */}
          <div>
            <label className="text-xs text-fr-text-muted">Username</label>
            <Input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              disabled={saving}
            />
          </div>

          {/* PASSWORD — only shown in create mode */}
          {!initial && (
            <div>
              <label className="text-xs text-fr-text-muted">Password</label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={saving}
              />
            </div>
          )}

          {/* ROLE */}
          <div>
            <label className="text-xs text-fr-text-muted">Role</label>
            <Select
              value={role}
              onValueChange={setRole}
              disabled={saving}
            >
              <SelectTrigger className="bg-black/40 border-fr-border text-fr-text">
                {role}
              </SelectTrigger>
              <SelectContent className="bg-fr-card border border-fr-border text-fr-text">
                <SelectItem value="player">Player</SelectItem>
                <SelectItem value="admin">Admin</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {/* ORG */}
          <div>
            <label className="text-xs text-fr-text-muted">Organization</label>
            <Select
              value={orgId}
              onValueChange={setOrgId}
              disabled={saving}
            >
              <SelectTrigger className="bg-black/40 border-fr-border text-fr-text">
                {orgId === "none"
                  ? "No organization"
                  : orgs.find((o) => o.id === orgId)?.name ?? "Select org"}
              </SelectTrigger>

              <SelectContent className="bg-fr-card border border-fr-border text-fr-text">
                <SelectItem value="none">No organization</SelectItem>
                {orgs.map((o) => (
                  <SelectItem key={o.id} value={o.id}>
                    {o.name}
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
          >
            Cancel
          </Button>

          <Button
            onClick={() => void handleSave()}
            disabled={saving}
            className="fr-btn fr-btn-brand fr-btn-solid"
          >
            {saving ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
