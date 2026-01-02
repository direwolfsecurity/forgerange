"use client";

import { useEffect, useState } from "react";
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

import { Plus, Edit2, Trash2 } from "lucide-react";

// -------------------------------------------------------
// Types
// -------------------------------------------------------
type TeamRole = {
  id: string | number;
  name: string;
  description?: string | null;
};

// -------------------------------------------------------
// MAIN PAGE
// -------------------------------------------------------
export default function TeamRolesPage() {
  const [roles, setRoles] = useState<TeamRole[]>([]);
  const [loading, setLoading] = useState(true);

  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [editRole, setEditRole] = useState<TeamRole | null>(null);
  const [saving, setSaving] = useState(false);

  // -------------------------------------------------------
  // Load roles
  // -------------------------------------------------------
  async function loadRoles() {
    setLoading(true);
    setError(null);

    try {
      const data = await api.listTeamRoles();
      setRoles(data || []);
    } catch (err: unknown) {
      console.error(err);
      const msg = err instanceof Error ? err.message : "Failed to load team roles";
      setError(msg);
    }
 finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadRoles();
  }, []);

  // -------------------------------------------------------
  // CREATE
  // -------------------------------------------------------
  async function handleCreateRole(payload: { name: string; description?: string | null }) {
    setSaving(true);
    setError(null);

    try {
      await api.createTeamRole(payload);
      setCreateOpen(false);
      await loadRoles();
    } catch (err: unknown) {
      console.error("Create failed:", err);
      const msg = err instanceof Error ? err.message : "Failed to create role";
      setError(msg);
    }
finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------
  // UPDATE
  // -------------------------------------------------------
  async function handleUpdateRole(
    id: string | number,
    payload: { name?: string; description?: string | null }
  ) {
    setSaving(true);
    setError(null);

    try {
      await api.updateTeamRole(String(id), payload);
      setEditRole(null);
      await loadRoles();
    } catch (err: unknown) {
      console.error("Update failed:", err);
      const msg = err instanceof Error ? err.message : "Failed to update role";
      setError(msg);
    }
 finally {
      setSaving(false);
    }
  }

  // -------------------------------------------------------
  // DELETE
  // -------------------------------------------------------
  async function handleDeleteRole(role: TeamRole) {
    if (!confirm(`Delete team role "${role.name}"?`)) return;

    try {
      await api.deleteTeamRole(String(role.id));
      await loadRoles();
    } catch (err: unknown) {
      console.error("Delete failed:", err);
      const msg = err instanceof Error ? err.message : "Failed to delete role";
      setError(msg);
    }

  }

  // -------------------------------------------------------
  // RENDER
  // -------------------------------------------------------
  if (loading) {
    return <div className="p-8 text-fr-text-muted text-sm">Loading team roles…</div>;
  }

  return (
    <div className="p-8 space-y-6">
      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-purple-200">Team Roles</h1>
          <p className="text-sm text-fr-text-muted">
            Manage functional roles assignable to team members.
          </p>
        </div>

        <Button className="fr-btn fr-btn-brand fr-btn-solid" onClick={() => setCreateOpen(true)}>
          <Plus className="w-4 h-4 mr-1" />
          Create Role
        </Button>
      </div>

      {/* ERROR */}
      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-900/40 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      )}

      {/* ROLES LIST */}
      <div className="border border-fr-border rounded-xl bg-fr-card shadow-fr-soft overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-fr-border">
            <tr className="text-left text-xs uppercase tracking-wide text-fr-text-muted">
              <th className="px-4 py-2">Name</th>
              <th className="px-4 py-2">Description</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {roles.map((role) => (
              <tr
                key={role.id}
                className="border-b border-fr-border/60 hover:bg-fr-bg-alt/40 transition-colors"
              >
                <td className="px-4 py-2 text-fr-text">{role.name}</td>
                <td className="px-4 py-2 text-fr-text-muted">
                  {role.description || <span className="opacity-50">none</span>}
                </td>

                <td className="px-4 py-2 text-right flex justify-end gap-2">
                  {/* EDIT */}
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => setEditRole(role)}
                    className="text-blue-300 hover:text-blue-100 hover:bg-blue-500/20"
                  >
                    <Edit2 className="w-4 h-4" />
                  </Button>

                  {/* DELETE */}
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => handleDeleteRole(role)}
                    className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                </td>
              </tr>
            ))}

            {roles.length === 0 && (
              <tr>
                <td colSpan={3} className="text-center py-4 text-fr-text-muted">
                  No team roles created yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* CREATE DIALOG */}
      <RoleDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Create Team Role"
        saving={saving}
        onSubmit={(payload) => handleCreateRole(payload)}
      />

      {/* EDIT DIALOG */}
      <RoleDialog
        open={!!editRole}
        onOpenChange={(open) => setEditRole(open ? editRole : null)}
        title={editRole ? `Edit: ${editRole.name}` : "Edit Role"}
        initial={editRole ?? undefined}
        saving={saving}
        onSubmit={(payload) => {
        if (!editRole) return;
            return handleUpdateRole(editRole.id, payload);
        }}
       />

    </div>
  );
}

// ===================================================================
// ROLE DIALOG COMPONENT
// ===================================================================
type RoleDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  saving?: boolean;
  onSubmit: (data: { name: string; description: string | null }) => void | Promise<void>;
  initial?: TeamRole;
};

function RoleDialog({
  open,
  onOpenChange,
  title,
  onSubmit,
  initial,
  saving,
}: RoleDialogProps) {
  const [name, setName] = useState(initial?.name || "");
  const [description, setDescription] = useState(initial?.description || "");

 // eslint-disable-next-line react-hooks/set-state-in-effect
useEffect(() => {
  if (initial) {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setName(initial.name);

    // eslint-disable-next-line react-hooks/set-state-in-effect
    setDescription(initial.description || "");
  } else {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setName("");

    // eslint-disable-next-line react-hooks/set-state-in-effect
    setDescription("");
  }
}, [initial, open]);



  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-fr-card border border-fr-border">
        <DialogHeader>
          <DialogTitle className="text-fr-blue">{title}</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          <div>
            <label className="text-xs text-fr-text-muted">Role Name</label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Firewall Admin"
              className="bg-fr-bg-alt border-fr-border text-fr-text"
            />
          </div>

          <div>
            <label className="text-xs text-fr-text-muted">Description</label>
            <Input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional description"
              className="bg-fr-bg-alt border-fr-border text-fr-text"
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
            Cancel
          </Button>

          <Button
            onClick={() => onSubmit({ name: name.trim(), description: description.trim() || null })}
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
