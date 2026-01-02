"use client";

import { useEffect, useState } from "react";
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
// ROLE DEFINITIONS (must mirror backend RoleType enum exactly)
// ===================================================================

const ROLE_OPTIONS = [
  { value: "admin", label: "Admin" },
  { value: "instructor", label: "Instructor" },
  { value: "player", label: "Player" },
  { value: "observer", label: "Observer" },
] as const;

// ===================================================================
// SHARED DIALOG PAYLOAD
// ===================================================================

type UserDialogPayload = {
  username: string;
  password?: string; // only for create
  role: string;
  org_id: string | null;
};

// ===================================================================
// USERS ADMIN PAGE
// ===================================================================

export default function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [teams, setTeams] = useState<Team[]>([]); // reserved for future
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
      setError(err instanceof Error ? err.message : "Failed to load users");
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
      await api.createUser({
        username: payload.username,
        password: payload.password ?? "",
        role: payload.role,
        org_id: payload.org_id,
      });

      setCreateOpen(false);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create user");
    } finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------------
  // UPDATE USER
  // -------------------------------------------------------------
  async function handleUpdateUser(
    userId: string,
    payload: UserDialogPayload
  ): Promise<void> {
    setSaving(true);
    setError(null);

    try {
      await api.updateUser(userId, {
        username: payload.username || undefined,
        role: payload.role || undefined,
        org_id: payload.org_id,
      });

      setEditUser(null);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update user");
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
      setError(err instanceof Error ? err.message : "Failed to delete user");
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
      setError(err instanceof Error ? err.message : "Failed to reset password");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="p-8 text-sm text-slate-300">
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
          <Plus className="w-4 h-4 mr-1" />
          New User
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
                <td className="px-4 py-2 text-fr-text-muted">
                  {ROLE_OPTIONS.find((r) => r.value === u.role)?.label ?? u.role}
                </td>
                <td className="px-4 py-2 text-fr-text-muted">
                  {orgs.find((o) => o.id === u.org_id)?.name ?? "—"}
                </td>

                <td className="px-4 py-2 text-right flex justify-end gap-3">
                  <Button
                    size="icon"
                    variant="ghost"
                    className="text-blue-300 hover:text-blue-100 hover:bg-blue-500/20"
                    title="Edit User"
                    onClick={() => setEditUser(u)}
                  >
                    <Edit2 className="w-4 h-4" />
                  </Button>

                  <Button
                    size="icon"
                    variant="ghost"
                    className="text-yellow-300 hover:text-yellow-100 hover:bg-yellow-500/20"
                    title="Reset Password"
                    onClick={() => void handleResetPassword(u.id)}
                  >
                    <KeyRound className="w-4 h-4" />
                  </Button>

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
        onSubmit={(data) =>
          editUser ? handleUpdateUser(editUser.id, data) : undefined
        }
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
  // -------------------------------------------------------------
  // Initialize state ONCE from initial
  // -------------------------------------------------------------
  const [username, setUsername] = useState(() => initial?.username ?? "");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<string>(() => initial?.role ?? "player");
  const [orgId, setOrgId] = useState<string>(
    () => initial?.org_id ?? "none"
  );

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

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      /* 👇 key forces remount when switching users */
      key={initial?.id ?? "create"}
    >
      <DialogContent className="bg-slate-950 border border-fr-border">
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
              className="bg-black/40 border-fr-border text-fr-text"
            />
          </div>

          {/* PASSWORD */}
          {!initial && (
            <div>
              <label className="text-xs text-fr-text-muted">Password</label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={saving}
                className="bg-black/40 border-fr-border text-fr-text"
              />
            </div>
          )}

          {/* ROLE */}
          <div>
            <label className="text-xs text-fr-text-muted">Role</label>
            <Select value={role} onValueChange={setRole} disabled={saving}>
              <SelectTrigger className="bg-black/40 border-fr-border text-fr-text">
                {ROLE_OPTIONS.find((r) => r.value === role)?.label ?? role}
              </SelectTrigger>
              <SelectContent className="bg-slate-950 border border-fr-border text-fr-text">
                {ROLE_OPTIONS.map((r) => (
                  <SelectItem key={r.value} value={r.value}>
                    {r.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* ORGANIZATION */}
          <div>
            <label className="text-xs text-fr-text-muted">Organization</label>
            <Select value={orgId} onValueChange={setOrgId} disabled={saving}>
              <SelectTrigger className="bg-black/40 border-fr-border text-fr-text">
                {orgId === "none"
                  ? "No organization"
                  : orgs.find((o) => o.id === orgId)?.name ??
                    "Select organization"}
              </SelectTrigger>
              <SelectContent className="bg-slate-950 border border-fr-border text-fr-text">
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
            disabled={saving}
            onClick={() => onOpenChange(false)}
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

