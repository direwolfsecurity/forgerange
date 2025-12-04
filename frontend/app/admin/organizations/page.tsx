"use client";

import {
  useEffect,
  useMemo,
  useState,
  Fragment,
  type CSSProperties,
} from "react";
import { useForm } from "react-hook-form";
import { api } from "@/lib/api";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";

import {
  ChevronDown,
  ChevronRight,
  Edit2,
  Trash2,
  Plus,
  Image as ImageIcon,
} from "lucide-react";

// -------------------------------
// Types – aligned to backend
// -------------------------------
type OrgTeamMemberUser = {
  id: string;
  username: string;
  email?: string | null;
};

type OrgTeamMember = {
  id: string;
  user: OrgTeamMemberUser;
};

type OrgTeam = {
  id: string;
  name: string;
  color?: string | null;
  logo_url?: string | null;
  members: OrgTeamMember[];
};

type Organization = {
  id: string;
  name: string;
  description?: string | null;
  created_at?: string;
  teams?: OrgTeam[];
};

type User = {
  id: string;
  username: string;
  email?: string | null;
  role: string;
  org_id?: string | null;
  team_id?: string | null;
};

type HexStyle = CSSProperties & {
  "--team-color"?: string;
};

// ===================================================================
// MAIN PAGE
// ===================================================================
export default function OrganizationsPage() {
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [expandedOrgId, setExpandedOrgId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [editOrg, setEditOrg] = useState<Organization | null>(null);

  // ----------------------------------------------------------
  // Load data (orgs + users)
  // ----------------------------------------------------------
  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [orgData, userData] = await Promise.all([
        api.listOrgs(),
        api.listUsers(),
      ]);

      setOrgs(orgData ?? []);
      setUsers(userData ?? []);
    } catch (err: unknown) {
      console.error("Failed to load org/teams/users:", err);
      const message =
        err instanceof Error
          ? err.message
          : "Failed to load organizations, teams, and users";
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  // ----------------------------------------------------------
  // ORG-LEVEL USERS
  // (Users with org_id but no team)
  // ----------------------------------------------------------
  const orgOnlyUsersByOrg = useMemo(() => {
    const map: Record<string, User[]> = {};
    for (const u of users) {
      if (!u.org_id || u.team_id) continue;
      if (!map[u.org_id]) map[u.org_id] = [];
      map[u.org_id].push(u);
    }
    return map;
  }, [users]);

  // ----------------------------------------------------------
  // Create / Update / Delete ORG
  // ----------------------------------------------------------
  async function handleCreateOrg(payload: {
    name: string;
    description: string | null;
  }) {
    setSaving(true);
    setError(null);
    try {
      await api.createOrg(payload);
      setCreateOpen(false);
      await loadAll();
    } catch (err: unknown) {
      console.error("Create org failed:", err);
      const message =
        err instanceof Error ? err.message : "Failed to create organization";
      setError(message);
    } finally {
      setSaving(false);
    }
  }

  async function handleUpdateOrg(
    id: string,
    payload: { name: string; description: string | null },
  ) {
    setSaving(true);
    setError(null);
    try {
      await api.updateOrg(id, payload);
      setEditOrg(null);
      await loadAll();
    } catch (err: unknown) {
      console.error("Update org failed:", err);
      const message =
        err instanceof Error ? err.message : "Failed to update organization";
      setError(message);
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteOrg(org: Organization) {
    if (!confirm(`Delete organization "${org.name}"?`)) return;
    setError(null);
    try {
      await api.deleteOrg(org.id);
      await loadAll();
    } catch (err: unknown) {
      console.error("Delete org failed:", err);
      const message =
        err instanceof Error ? err.message : "Failed to delete organization";
      setError(message);
    }
  }

  // ----------------------------------------------------------
  // Render
  // ----------------------------------------------------------
  if (loading) {
    return (
      <div className="p-8 text-sm text-fr-text-muted">
        Loading organizations, teams, and users…
      </div>
    );
  }

  return (
    <div className="p-8 space-y-6">
      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-purple-200">Organizations</h1>
          <p className="text-sm text-fr-text-muted">
            Expand an organization to view its teams, colors, logos, and users.
          </p>
        </div>

        <Button
          className="fr-btn fr-btn-brand fr-btn-solid"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="w-4 h-4" />
          <span>Create Organization</span>
        </Button>
      </div>

      {/* ERROR BANNER */}
      {error && (
        <div className="rounded-md border border-red-500/60 bg-red-500/10 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      )}

      {/* ORGS TABLE + EXPANSION */}
      <div className="border border-fr-border rounded-xl overflow-hidden bg-fr-card shadow-fr-soft">
        <table className="w-full text-left text-sm text-fr-text">
          <thead className="border-b border-fr-border bg-fr-card">
            <tr>
              <th className="py-2 px-3 w-10" />
              <th className="py-2 px-3">Name</th>
              <th className="py-2 px-3">Description</th>
              <th className="py-2 px-3">Created</th>
              <th className="py-2 px-3 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {orgs.map((org) => {
              const isExpanded = expandedOrgId === org.id;
              const orgTeams = org.teams || [];
              const orgUsersNoTeam = orgOnlyUsersByOrg[org.id] || [];

              return (
                <Fragment key={org.id}>
                  {/* MAIN ORG ROW */}
                  <tr
                    className="border-b border-fr-border/60 hover:bg-fr-bg-alt/40 cursor-pointer transition-colors"
                    onClick={() =>
                      setExpandedOrgId(isExpanded ? null : org.id)
                    }
                  >
                    <td className="py-2 px-3 align-middle">
                      {isExpanded ? (
                        <ChevronDown className="w-4 h-4 text-fr-text-muted" />
                      ) : (
                        <ChevronRight className="w-4 h-4 text-fr-text-muted" />
                      )}
                    </td>

                    <td className="py-2 px-3 align-middle font-semibold">
                      {org.name}
                    </td>

                    <td className="py-2 px-3 align-middle text-fr-text-muted">
                      {org.description || (
                        <span className="opacity-50">none</span>
                      )}
                    </td>

                    <td className="py-2 px-3 align-middle text-xs text-fr-text-muted">
                      {org.created_at
                        ? new Date(org.created_at).toLocaleString()
                        : "—"}
                    </td>

                    <td
                      className="py-2 px-3 text-right align-middle"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button
                        size="icon"
                        variant="ghost"
                        className="mr-1 text-fr-text hover:bg-fr-bg-alt/80"
                        onClick={() => setEditOrg(org)}
                        title="Edit organization"
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                        onClick={() => handleDeleteOrg(org)}
                        title="Delete organization"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </td>
                  </tr>

                  {/* EXPANDED CONTENT ROW */}
                  {isExpanded && (
                    <tr className="bg-fr-bg-alt/60 border-b border-fr-border/80">
                      <td colSpan={5} className="py-4 px-4">
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          {/* TEAMS PANEL */}
                          <div className="border border-fr-border rounded-lg p-4 bg-fr-bg-alt/60">
                            <div className="flex justify-between items-center mb-3">
                              <h3 className="text-sm font-semibold text-fr-blue">
                                Teams in {org.name}
                              </h3>
                              <span className="text-xs text-fr-text-muted">
                                {orgTeams.length} team
                                {orgTeams.length === 1 ? "" : "s"}
                              </span>
                            </div>

                            {orgTeams.length === 0 ? (
                              <p className="text-xs text-fr-text-muted">
                                No teams in this organization yet.
                              </p>
                            ) : (
                              <div className="space-y-3 max-h-72 overflow-auto pr-1">
                                {orgTeams.map((team) => {
                                  const teamUsers =
                                    team.members?.map((m) => ({
                                      id: m.user.id,
                                      username: m.user.username,
                                      email: m.user.email,
                                      role: "member", // TODO: wire actual role later
                                    })) ?? [];

                                  const teamColor = team.color || "#1c89ff";

                                  const hexStyle: HexStyle = {
                                    "--team-color": teamColor,
                                  };

                                  return (
                                    <div
                                      key={team.id}
                                      className="border border-fr-border rounded-md p-3 bg-fr-card/60"
                                    >
                                      <div className="flex items-center justify-between gap-3 mb-2">
                                        {/* HEX LOGO */}
                                        <div
                                          className="fr-hex-wrap fr-team-glow w-14 h-14"
                                          style={hexStyle}
                                        >
                                          <div className="fr-hex w-full h-full bg-fr-bg-alt border border-fr-border flex items-center justify-center shadow-fr-soft">
                                            {team.logo_url ? (
                                              <img
                                                src={team.logo_url}
                                                alt={`${team.name} logo`}
                                                className="w-full h-full object-cover"
                                              />
                                            ) : (
                                              <ImageIcon className="w-6 h-6 text-fr-text-muted" />
                                            )}
                                          </div>
                                        </div>

                                        <div className="flex-1 flex flex-col items-end gap-1">
                                          <span className="text-sm font-semibold text-fr-text">
                                            {team.name}
                                          </span>
                                          <span className="text-[11px] text-fr-text-muted">
                                            {teamUsers.length} user
                                            {teamUsers.length === 1
                                              ? ""
                                              : "s"}
                                          </span>
                                        </div>
                                      </div>

                                      {teamUsers.length > 0 ? (
                                        <table className="w-full text-[11px] text-fr-text">
                                          <thead>
                                            <tr className="border-b border-fr-border/60">
                                              <th className="py-1 pr-2 text-left">
                                                Username
                                              </th>
                                              <th className="py-1 pr-2 text-left">
                                                Email
                                              </th>
                                              <th className="py-1 pr-2 text-left">
                                                Role
                                              </th>
                                            </tr>
                                          </thead>
                                          <tbody>
                                            {teamUsers.map((u) => (
                                              <tr
                                                key={u.id}
                                                className="border-b border-fr-border/40"
                                              >
                                                <td className="py-0.5 pr-2">
                                                  {u.username}
                                                </td>
                                                <td className="py-0.5 pr-2">
                                                  {u.email}
                                                </td>
                                                <td className="py-0.5 pr-2">
                                                  {u.role}
                                                </td>
                                              </tr>
                                            ))}
                                          </tbody>
                                        </table>
                                      ) : (
                                        <p className="text-[11px] text-fr-text-muted">
                                          No users on this team yet.
                                        </p>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>

                          {/* ORG-LEVEL USERS */}
                          <div className="border border-fr-border rounded-lg p-4 bg-fr-bg-alt/60">
                            <div className="flex justify-between items-center mb-3">
                              <h3 className="text-sm font-semibold text-fr-blue">
                                Org-level users in {org.name}
                              </h3>
                              <span className="text-xs text-fr-text-muted">
                                {orgUsersNoTeam.length} user
                                {orgUsersNoTeam.length === 1 ? "" : "s"}
                              </span>
                            </div>

                            {orgUsersNoTeam.length === 0 ? (
                              <p className="text-xs text-fr-text-muted">
                                No users directly assigned to this organization.
                              </p>
                            ) : (
                              <div className="max-h-72 overflow-auto">
                                <table className="w-full text-xs text-fr-text">
                                  <thead>
                                    <tr className="border-b border-fr-border/60">
                                      <th className="py-1 pr-2 text-left">
                                        Username
                                      </th>
                                      <th className="py-1 pr-2 text-left">
                                        Email
                                      </th>
                                      <th className="py-1 pr-2 text-left">
                                        Role
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {orgUsersNoTeam.map((u) => (
                                      <tr
                                        key={u.id}
                                        className="border-b border-fr-border/40"
                                      >
                                        <td className="py-1 pr-2">
                                          {u.username}
                                        </td>
                                        <td className="py-1 pr-2">
                                          {u.email || (
                                            <span className="opacity-50">
                                              no email
                                            </span>
                                          )}
                                        </td>
                                        <td className="py-1 pr-2">{u.role}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            )}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* CREATE MODAL */}
      <OrgDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        title="Create Organization"
        onSubmit={handleCreateOrg}
        saving={saving}
      />

      {/* EDIT MODAL */}
      <OrgDialog
        open={!!editOrg}
        onOpenChange={(isOpen) => setEditOrg(isOpen ? editOrg : null)}
        title={editOrg ? `Edit: ${editOrg.name}` : "Edit Organization"}
        initial={editOrg ?? undefined}
        onSubmit={(data) =>
          editOrg ? handleUpdateOrg(editOrg.id, data) : Promise.resolve()
        }
        saving={saving}
      />
    </div>
  );
}

// ===================================================================
// ORG DIALOG COMPONENT (react-hook-form)
// ===================================================================
type OrgDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  onSubmit: (data: { name: string; description: string | null }) =>
    void | Promise<void>;
  initial?: Organization;
  saving?: boolean;
};

type OrgFormValues = {
  name: string;
  description: string;
};

const EMPTY_VALUES: OrgFormValues = {
  name: "",
  description: "",
};

function OrgDialog({
  open,
  onOpenChange,
  title,
  onSubmit,
  initial,
  saving,
}: OrgDialogProps) {
  const {
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting },
  } = useForm<OrgFormValues>({
    defaultValues: EMPTY_VALUES,
  });

  // Reset form whenever dialog opens or initial changes
  useEffect(() => {
    if (open) {
      if (initial) {
        reset({
          name: initial.name ?? "",
          description: initial.description ?? "",
        });
      } else {
        reset(EMPTY_VALUES);
      }
    }
  }, [open, initial, reset]);

  const onSubmitForm = handleSubmit(async (values) => {
    if (!values.name.trim()) return;

    await onSubmit({
      name: values.name.trim(),
      description: values.description.trim() || null,
    });
  });

  const disabled = saving || isSubmitting;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-fr-card border border-fr-border">
        <DialogHeader>
          <DialogTitle className="text-fr-blue">{title}</DialogTitle>
        </DialogHeader>

        <form onSubmit={onSubmitForm} className="space-y-3 py-2">
          <div>
            <label className="text-xs text-fr-text-muted">Name</label>
            <Input
              {...register("name")}
              className="bg-fr-bg-alt border-fr-border text-fr-text"
              placeholder="Organization name"
              disabled={disabled}
            />
          </div>

          <div>
            <label className="text-xs text-fr-text-muted">Description</label>
            <Textarea
              {...register("description")}
              className="bg-fr-bg-alt border-fr-border text-fr-text"
              rows={3}
              placeholder="Optional description"
              disabled={disabled}
            />
          </div>

          <DialogFooter className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              className="border-fr-border text-fr-text hover:bg-fr-bg-alt/60"
              disabled={disabled}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              className="fr-btn fr-btn-brand fr-btn-solid"
              disabled={disabled}
            >
              {disabled ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
