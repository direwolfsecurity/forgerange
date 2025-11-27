// app/admin/users/page.tsx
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

import { Shield, Plus, Edit2, Trash2, KeyRound } from "lucide-react";

// ⭐ Identicon
import { ForgeIdenticon } from "@/components/forge-identicons";

// -------------------------------
// Types – aligned with backend
// -------------------------------
type RoleType = "admin" | "instructor" | "player" | "observer";

type AvatarVariant = "hexcell" | "packetstorm";

type Organization = {
  id: string;
  name: string;
};

type UserTeamMini = {
  id: string;
  name: string;
  color?: string | null;
  logo_url?: string | null;
  org_id?: string | null;
};

type User = {
  id: string;
  username: string;
  email: string | null;
  role: RoleType;
  org_id: string | null;
  created_at?: string;
  updated_at?: string;

  // Avatar
  avatar_variant?: AvatarVariant | null;
  avatar_color?: string | null;

  // NEW — teams (backend join table)
  teams: UserTeamMini[];
};

// Utility: Role labels
const ROLE_LABELS: Record<RoleType, string> = {
  admin: "Admin",
  instructor: "Instructor",
  player: "Player",
  observer: "Observer",
};

// Avatar styles
const AVATAR_VARIANTS: { id: AvatarVariant; label: string }[] = [
  { id: "hexcell", label: "Hexcell" },
  { id: "packetstorm", label: "Packetstorm" },
];

// ===================================================================
// MAIN PAGE
// ===================================================================
export default function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState<User | null>(null);
  const [passwordUser, setPasswordUser] = useState<User | null>(null);

  // Load data
  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [userData, orgData] = await Promise.all([
        api.listUsers(),
        api.listOrgs(),
      ]);

      setUsers(userData || []);
      setOrgs(orgData || []);
    } catch (err: any) {
      console.error("Failed to load users/orgs:", err);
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

  // Create / Update / Delete
  async function handleCreateUser(payload: {
    username: string;
    email: string | null;
    password: string;
    role: RoleType;
    org_id: string | null;
    avatar_variant: AvatarVariant;
    avatar_color: string | null;
  }) {
    setSaving(true);
    setError(null);
    try {
      await api.createUser({
        username: payload.username,
        email: payload.email || undefined,
        password: payload.password,
        role: payload.role,
        org_id: payload.org_id,
        avatar_variant: payload.avatar_variant,
        avatar_color: payload.avatar_color,
      });

      setCreateOpen(false);
      await loadAll();
    } catch (err: any) {
      console.error("Create user failed:", err);
      setError(err?.message || "Failed to create user");
    } finally {
      setSaving(false);
    }
  }

  async function handleUpdateUser(
    id: string,
    payload: {
      username: string;
      email: string | null;
      role: RoleType;
      org_id: string | null;
      avatar_variant: AvatarVariant;
      avatar_color: string | null;
    }
  ) {
    setSaving(true);
    setError(null);
    try {
      await api.updateUser(id, {
        username: payload.username,
        email: payload.email || undefined,
        role: payload.role,
        org_id: payload.org_id,
        avatar_variant: payload.avatar_variant,
        avatar_color: payload.avatar_color,
      });

      setEditUser(null);
      await loadAll();
    } catch (err: any) {
      console.error("Update user failed:", err);
      setError(err?.message || "Failed to update user");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteUser(user: User) {
    if (!confirm(`Delete user "${user.username}"?`)) return;
    setError(null);
    try {
      await api.deleteUser(user.id);
      await loadAll();
    } catch (err: any) {
      console.error("Delete user failed:", err);
      setError(err?.message || "Failed to delete user");
    }
  }

  async function handleResetPassword(userId: string, newPassword: string) {
    setSaving(true);
    setError(null);
    try {
      await api.resetUserPassword(userId, newPassword);
      setPasswordUser(null);
    } catch (err: any) {
      console.error("Password reset failed:", err);
      setError(err?.message || "Failed to reset password");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="p-8 text-sm text-fr-text-muted">
        Loading users and organizations…
      </div>
    );
  }

  return (
    <div className="p-8 space-y-6">
      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">
            <span className="bg-fr-gradient bg-clip-text rounded-lg px-3 py-1">
              Users
            </span>
          </h1>
          <p className="text-sm text-fr-text-muted">
            Manage users, roles, organizations, and team memberships.
          </p>
        </div>

        <Button
          className="fr-btn fr-btn-brand fr-btn-solid"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4 mr-2" />
          Create User
        </Button>
      </div>

      {/* ERROR */}
      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-900/40 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      )}

      {/* USERS TABLE */}
      <div className="bg-fr-card border border-fr-border rounded-xl overflow-hidden shadow-fr-soft">
        <table className="w-full text-sm">
          <thead className="border-b border-fr-border bg-fr-card">
            <tr className="text-left text-xs uppercase tracking-wide text-fr-text-muted">
              <th className="px-4 py-2">User</th>
              <th className="px-4 py-2">Email</th>
              <th className="px-4 py-2">Role</th>
              <th className="px-4 py-2">Organization</th>
              <th className="px-4 py-2">Teams</th>
              <th className="px-4 py-2">Created</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {users.map((user) => {
              const org = user.org_id ? orgById[user.org_id] : null;

              const avatarVariant: AvatarVariant =
                user.avatar_variant || "hexcell";

              const previewColor = user.avatar_color || null;

              return (
                <tr
                  key={user.id}
                  className="border-b border-fr-border/60 hover:bg-fr-bg-alt/40 transition-colors"
                >
                  {/* USER */}
                  <td className="px-4 py-2">
                    <div className="flex items-center gap-2">
                      <ForgeIdenticon
                        seed={user.id}
                        variant={avatarVariant}
                        accentColor={previewColor}
                        className="w-8 h-8"
                      />

                      <div className="flex flex-col">
                        <span className="text-sm text-fr-text font-medium">
                          {user.username}
                        </span>
                        <span className="text-[11px] text-fr-text-muted">
                          {user.id}
                        </span>
                      </div>
                    </div>
                  </td>

                  {/* EMAIL */}
                  <td className="px-4 py-2 align-top">
                    {user.email || "—"}
                  </td>

                  {/* ROLE */}
                  <td className="px-4 py-2 align-top">
                    <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full border border-fr-border text-fr-text">
                      <Shield className="w-3 h-3" />
                      {ROLE_LABELS[user.role]}
                    </span>
                  </td>

                  {/* ORG */}
                  <td className="px-4 py-2 align-top">
                    {org ? (
                      <span className="text-sm text-fr-text">{org.name}</span>
                    ) : (
                      <span className="text-sm text-fr-text-muted">No org</span>
                    )}
                  </td>

                  {/* TEAMS — FANCY HEX LINKS */}
                  <td className="px-4 py-2 align-top">
                    {user.teams?.length ? (
                      <div className="flex flex-wrap gap-2">
                        {user.teams.map((team) => {
                          const color = team.color || "#1c89ff";

                          return (
                            <a
                              key={team.id}
                              href={`/admin/teams/${team.id}`}
                              className="fr-hex-wrap fr-team-glow w-8 h-8 block"
                              style={{
                                ["--team-color" as any]: color,
                              }}
                              title={`View ${team.name}`}
                            >
                              <div className="fr-hex w-full h-full bg-fr-bg-alt border border-fr-border flex items-center justify-center overflow-hidden">
                                {team.logo_url ? (
                                  <img
                                    src={team.logo_url}
                                    alt={team.name}
                                    className="w-full h-full object-cover"
                                  />
                                ) : (
                                  <span className="text-[9px] text-fr-text-muted px-1 text-center">
                                    {team.name[0]?.toUpperCase()}
                                  </span>
                                )}
                              </div>
                            </a>
                          );
                        })}
                      </div>
                    ) : (
                      <span className="text-sm text-fr-text-muted">—</span>
                    )}
                  </td>

                  {/* CREATED */}
                  <td className="px-4 py-2 align-top">
                    <span className="text-xs text-fr-text-muted">
                      {user.created_at
                        ? new Date(user.created_at).toLocaleString()
                        : "—"}
                    </span>
                  </td>

                  {/* ACTIONS */}
                  <td className="px-4 py-2 align-top">
                    <div className="flex items-center justify-end gap-1">
                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => setEditUser(user)}
                        className="text-fr-text hover:bg-fr-bg-alt/60"
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => setPasswordUser(user)}
                        className="text-fr-text hover:bg-fr-bg-alt/60"
                        title="Reset password"
                      >
                        <KeyRound className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={() => handleDeleteUser(user)}
                        className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            })}

            {/* EMPTY */}
            {users.length === 0 && (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-6 text-center text-sm text-fr-text-muted"
                >
                  No users found. Create the first one to get started.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* CREATE */}
      <UserDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Create User"
        orgs={orgs}
        onSubmit={handleCreateUser}
        saving={saving}
        mode="create"
      />

      {/* EDIT */}
      <UserDialog
        open={!!editUser}
        onOpenChange={(isOpen) => setEditUser(isOpen ? editUser : null)}
        title={editUser ? `Edit: ${editUser.username}` : "Edit User"}
        initial={editUser ?? undefined}
        orgs={orgs}
        onSubmit={(data) =>
          editUser ? handleUpdateUser(editUser.id, data) : Promise.resolve()
        }
        saving={saving}
        mode="edit"
      />

      {/* RESET PASSWORD */}
      <PasswordDialog
        open={!!passwordUser}
        onOpenChange={(isOpen) => setPasswordUser(isOpen ? passwordUser : null)}
        user={passwordUser}
        saving={saving}
        onSubmit={(pwd) =>
          passwordUser
            ? handleResetPassword(passwordUser.id, pwd)
            : Promise.resolve()
        }
      />
    </div>
  );
}

// ===================================================================
// USER DIALOG (Create / Edit)
// ===================================================================
type UserDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  orgs: Organization[];
  onSubmit: (data: {
    username: string;
    email: string | null;
    password: string;
    role: RoleType;
    org_id: string | null;
    avatar_variant: AvatarVariant;
    avatar_color: string | null;
  }) => void | Promise<void>;
  initial?: User;
  saving?: boolean;
  mode: "create" | "edit";
};

function UserDialog({
  open,
  onOpenChange,
  title,
  orgs,
  onSubmit,
  initial,
  saving,
  mode,
}: UserDialogProps) {
  const [username, setUsername] = useState(initial?.username || "");
  const [email, setEmail] = useState(initial?.email || "");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<RoleType>(initial?.role || "player");
  const [orgId, setOrgId] = useState<string | "none">(
    initial?.org_id || "none"
  );

  // Avatar
  const [avatarVariant, setAvatarVariant] = useState<AvatarVariant>(
    initial?.avatar_variant || "hexcell"
  );
  const [avatarColor, setAvatarColor] = useState<string | null>(
    initial?.avatar_color || null
  );
  const [inheritColor, setInheritColor] = useState<boolean>(
    initial?.avatar_color ? false : true
  );

  const previewColor = inheritColor ? null : avatarColor;

  useEffect(() => {
    if (initial && mode === "edit") {
      setUsername(initial.username || "");
      setEmail(initial.email || "");
      setRole(initial.role || "player");
      setOrgId(initial.org_id || "none");

      setAvatarVariant(initial.avatar_variant || "hexcell");
      setAvatarColor(initial.avatar_color || null);
      setInheritColor(initial.avatar_color ? false : true);

      setPassword("");
    }

    if (!initial && mode === "create") {
      setUsername("");
      setEmail("");
      setPassword("");
      setRole("player");
      setOrgId("none");

      setAvatarVariant("hexcell");
      setAvatarColor(null);
      setInheritColor(true);
    }
  }, [initial, mode, open]);

  const handleSave = async () => {
    if (!username.trim()) return;
    if (mode === "create" && !password.trim()) return;

    await onSubmit({
      username: username.trim(),
      email: email.trim() || null,
      password: password,
      role,
      org_id: orgId === "none" ? null : orgId,
      avatar_variant: avatarVariant,
      avatar_color: inheritColor ? null : avatarColor,
    });
  };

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
              className="bg-fr-bg-alt border-fr-border text-fr-text"
              placeholder="Username"
            />
          </div>

          {/* EMAIL */}
          <div>
            <label className="text-xs text-fr-text-muted">Email</label>
            <Input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="bg-fr-bg-alt border-fr-border text-fr-text"
              placeholder="email@example.com"
            />
          </div>

          {/* PASSWORD (create only) */}
          {mode === "create" && (
            <div>
              <label className="text-xs text-fr-text-muted">Password</label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="bg-fr-bg-alt border-fr-border text-fr-text"
                placeholder="Temporary password"
              />
            </div>
          )}

          {/* ROLE */}
          <div>
            <label className="text-xs text-fr-text-muted">Role</label>
            <Select value={role} onValueChange={(v) => setRole(v as RoleType)}>
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-slate-100">
                {ROLE_LABELS[role]}
              </SelectTrigger>

              <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100">
                <SelectItem value="admin">Admin</SelectItem>
                <SelectItem value="instructor">Instructor</SelectItem>
                <SelectItem value="player">Player</SelectItem>
                <SelectItem value="observer">Observer</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {/* ORGANIZATION */}
          <div>
            <label className="text-xs text-fr-text-muted">Organization</label>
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

          {/* AVATAR */}
          <div className="border-t border-fr-border/60 pt-3 mt-4">
            <label className="text-xs text-fr-text-muted block mb-2">
              Avatar
            </label>

            <div className="flex items-center gap-3">
              {/* Preview */}
              <div className="w-10 h-10 rounded-md overflow-hidden border border-fr-border bg-fr-bg-alt flex items-center justify-center">
                <ForgeIdenticon
                  seed={initial?.id ?? `preview-${username || "user"}`}
                  variant={avatarVariant}
                  accentColor={previewColor}
                  className="w-full h-full"
                />
              </div>

              <div className="flex-1 space-y-2 text-xs text-fr-text-muted">
                {/* Style */}
                <div className="flex items-center gap-2">
                  <span className="whitespace-nowrap">Style:</span>
                  <Select
                    value={avatarVariant}
                    onValueChange={(v) => setAvatarVariant(v as AvatarVariant)}
                  >
                    <SelectTrigger className="h-7 w-[160px] bg-black/40 border-purple-500/40 text-slate-100 text-xs">
                      {
                        AVATAR_VARIANTS.find(
                          (opt) => opt.id === avatarVariant
                        )?.label
                      }
                    </SelectTrigger>

                    <SelectContent className="bg-slate-950 border border-purple-500/40 text-slate-100 text-xs">
                      {AVATAR_VARIANTS.map((opt) => (
                        <SelectItem key={opt.id} value={opt.id}>
                          {opt.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                {/* Color */}
                <div className="flex items-center gap-3">
                  <label className="flex items-center gap-1 cursor-pointer">
                    <input
                      type="checkbox"
                      className="h-3 w-3"
                      checked={inheritColor}
                      onChange={(e) => setInheritColor(e.target.checked)}
                    />
                    <span>Inherit team color</span>
                  </label>

                  {!inheritColor && (
                    <input
                      type="color"
                      value={avatarColor || "#1c89ff"}
                      onChange={(e) => setAvatarColor(e.target.value)}
                      className="h-6 w-10 rounded border-fr-border bg-fr-bg-alt"
                    />
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={!!saving}
            className="border-fr-border text-fr-text hover:bg-fr-bg-alt/60"
          >
            Cancel
          </Button>

          <Button
            onClick={handleSave}
            disabled={!!saving}
            className="fr-btn fr-btn-brand fr-btn-solid"
          >
            {saving ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// ===================================================================
// PASSWORD DIALOG
// ===================================================================
type PasswordDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  user: User | null;
  saving?: boolean;
  onSubmit: (password: string) => void | Promise<void>;
};

function PasswordDialog({
  open,
  onOpenChange,
  user,
  saving,
  onSubmit,
}: PasswordDialogProps) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");

  useEffect(() => {
    if (open) {
      setPassword("");
      setConfirm("");
    }
  }, [open, user?.id]);

  const handleSave = async () => {
    if (!password.trim()) return;
    if (password !== confirm) return;
    await onSubmit(password);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-fr-card border border-fr-border">
        <DialogHeader>
          <DialogTitle className="text-fr-blue">
            Reset Password{user ? `: ${user.username}` : ""}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          <div>
            <label className="text-xs text-fr-text-muted">New Password</label>
            <Input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="bg-fr-bg-alt border-fr-border text-fr-text"
              placeholder="New password"
            />
          </div>

          <div>
            <label className="text-xs text-fr-text-muted">
              Confirm Password
            </label>
            <Input
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              className="bg-fr-bg-alt border-fr-border text-fr-text"
              placeholder="Confirm password"
            />
          </div>
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={!!saving}
            className="border-fr-border text-fr-text hover:bg-fr-bg-alt/60"
          >
            Cancel
          </Button>

          <Button
            onClick={handleSave}
            disabled={!!saving}
            className="fr-btn fr-btn-brand fr-btn-solid"
          >
            {saving ? "Saving…" : "Set Password"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
