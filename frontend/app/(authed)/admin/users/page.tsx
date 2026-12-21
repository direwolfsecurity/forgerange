"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadUsers, canWriteUsers } from "@/lib/capabilities/directory";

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
import { Select, SelectTrigger, SelectContent, SelectItem } from "@/components/ui/select";

import type { User } from "@/lib/types";
import { Plus, Edit2, Trash2, KeyRound, Upload, ImageOff } from "lucide-react";
import { PersonPicture } from "@/components/account/AvatarPicker";
import { RosterDialog } from "./_components/RosterDialog";

/* ======================================================
 * Page
 * ====================================================== */

export default function AdminUsersPage() {
  const { capabilities, me } = useAppShell();

  const canRead = canReadUsers(capabilities);
  const canWrite = canWriteUsers(capabilities);
  // A teacher (players:reset) can give a PLAYER a new setup code, nothing more.
  const canResetPlayers = canWrite || capabilities.includes("players:reset");
  const isPlatformAdmin =
    capabilities.includes("*") || capabilities.includes("platform:admin");

  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);

  const [username, setUsername] = useState("");
  const [role, setRole] = useState("player");
  const [orgId, setOrgId] = useState<string>("");
  const [password, setPassword] = useState("");

  const [rosterOpen, setRosterOpen] = useState(false);
  const [setupCode, setSetupCode] = useState<{ username: string; setup_code: string } | null>(null);

  /* --------------------------------------------------
   * Load users
   * -------------------------------------------------- */

  // Only the first load shows "Loading users…". Later reloads are quiet, so
  // an open dialog (the roster's one-time setup codes) is not thrown away.
  async function load() {
    if (!canRead) return;

    setError(null);

    try {
      const data = await api.listUsers();
      setUsers(data ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [canRead]);

  /* --------------------------------------------------
   * Dialog helpers
   * -------------------------------------------------- */

  function openCreate() {
    setEditing(null);
    setUsername("");
    setRole("player");
    setOrgId(me.org_id); // default to current org
    setPassword("");
    setDialogOpen(true);
  }

  function openEdit(user: User) {
    setEditing(user);
    setUsername(user.username);
    setRole(user.role);
    setOrgId(user.org_id);
    setPassword("");
    setDialogOpen(true);
  }

  /* --------------------------------------------------
   * Save / Delete / Reset Password
   * -------------------------------------------------- */

  async function handleSave() {
    if (!canWrite || !username.trim() || !orgId) return;

    setSaving(true);
    setError(null);

    try {
      if (!editing) {
        await api.createUser({
          username: username.trim(),
          password,
          role,
          org_id: orgId,
        });
      } else {
        await api.updateUser(editing.id, {
          username: username.trim(),
          role,
          org_id: orgId,
        });
      }

      setDialogOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(user: User) {
    if (!isPlatformAdmin) return;

    if (!confirm(`Delete user "${user.username}"? This cannot be undone.`)) {
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await api.deleteUser(user.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setSaving(false);
    }
  }

  // Forgotten password: a new one-time setup code. The player's old
  // password stops working and they choose a new one at next login.
  async function handleNewSetupCode(user: User) {
    if (
      !confirm(
        `Give ${user.username} a new setup code? Their current password stops working until they log in with the code and choose a new one.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      const out = await api.newSetupCode(user.id);
      setSetupCode(out);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not make a setup code");
    }
  }

  // Take down a player's picture (anything not school-appropriate).
  async function handleRemovePicture(user: User) {
    if (!confirm(`Remove ${user.username}'s picture?`)) return;
    setError(null);
    try {
      await api.removeUserAvatar(user.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the picture");
    }
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view users.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading users…
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Users</h1>

        <div className="flex gap-2">
          <Button variant="outline" disabled={!canWrite} onClick={() => setRosterOpen(true)}>
            <Upload className="w-4 h-4 mr-1" />
            Import roster
          </Button>
          <Button disabled={!canWrite} onClick={openCreate}>
            <Plus className="w-4 h-4 mr-1" />
            Create User
          </Button>
        </div>
      </div>

      {setupCode && (
        <div className="rounded-md border px-3 py-2 text-sm flex items-center justify-between gap-4">
          <span>
            New setup code for <strong>{setupCode.username}</strong>:{" "}
            <span className="font-mono text-base">{setupCode.setup_code}</span>{" "}
            <span className="text-muted-foreground">(shown once)</span>
          </span>
          <Button size="sm" variant="ghost" onClick={() => setSetupCode(null)}>
            Hide
          </Button>
        </div>
      )}

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Username (handle)</th>
              <th className="px-3 py-2 text-left">Role</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-t hover:bg-muted/30">
                <td className="px-3 py-2">
                  <span className="flex items-center gap-2">
                    <PersonPicture username={u.username} avatarUrl={u.avatar_url} size={24} />
                    {u.username}
                  </span>
                </td>
                <td className="px-3 py-2">{u.role}</td>
                <td className="px-3 py-2 text-right">
                  <div className="flex justify-end gap-2">
                    <Button size="icon" variant="ghost" disabled={!canWrite} onClick={() => openEdit(u)}>
                      <Edit2 className="w-4 h-4" />
                    </Button>

                    <Button
                      size="icon"
                      variant="ghost"
                      title="New setup code"
                      aria-label={`New setup code for ${u.username}`}
                      disabled={!(canWrite || (canResetPlayers && u.role === "player"))}
                      onClick={() => void handleNewSetupCode(u)}
                    >
                      <KeyRound className="w-4 h-4" />
                    </Button>

                    {u.avatar_url && (
                      <Button
                        size="icon"
                        variant="ghost"
                        title="Remove picture"
                        aria-label={`Remove ${u.username}'s picture`}
                        onClick={() => void handleRemovePicture(u)}
                      >
                        <ImageOff className="w-4 h-4" />
                      </Button>
                    )}

                    <Button
                      size="icon"
                      variant="ghost"
                      disabled={!isPlatformAdmin}
                      onClick={() => handleDelete(u)}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </td>
              </tr>
            ))}

            {users.length === 0 && (
              <tr>
                <td colSpan={4} className="px-3 py-4 text-center text-muted-foreground">
                  No users found.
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
              {editing ? "Edit User" : "Create User"}
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Username (handle)</Label>
              <Input value={username} onChange={(e) => setUsername(e.target.value)} />
              <p className="text-xs text-muted-foreground">
                The player&apos;s hacker handle. No real names: keep who-is-who off this server.
              </p>
            </div>

            <div className="space-y-1">
              <Label>Role</Label>
              <Select value={role} onValueChange={setRole}>
                <SelectTrigger>
                  {role ? role : "Select role"}
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="player">Player</SelectItem>
                  <SelectItem value="instructor">Instructor</SelectItem>
                  {isPlatformAdmin && (
                    <SelectItem value="admin">Admin</SelectItem>
                  )}
                </SelectContent>
              </Select>
            </div>

            {!editing && (
              <div className="space-y-1">
                <Label>Password</Label>
                <Input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
            )}
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleSave} disabled={!username.trim()}>
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <RosterDialog
        open={rosterOpen}
        onOpenChange={setRosterOpen}
        onImported={() => void load()}
      />
    </div>
  );
}
