// src/pages/admin/Organizations.jsx

import React, {
  useState,
  useMemo,
  useEffect,
  Fragment,
} from "react";
import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import { api } from "@/api/forgerange/base";
import { useAuth } from "@/context/AuthContext";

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
  Edit2,
  Trash2,
  ChevronDown,
  ChevronRight,
  Plus,
} from "lucide-react";

// ===================================================================
// MAIN PAGE
// ===================================================================
export default function Organizations() {
  const { user, isLoading: authLoading } = useAuth();
  const queryClient = useQueryClient();

  const [expandedOrgId, setExpandedOrgId] = useState(null);
  const [editingOrg, setEditingOrg] = useState(null);
  const [showCreate, setShowCreate] = useState(false);

  // -----------------------------
  // FETCH ORGS
  // -----------------------------
  const {
    data: orgs,
    error: orgError,
    isLoading: orgLoading,
  } = useQuery({
    queryKey: ["orgs"],
    queryFn: async () => (await api.get("/orgs")).data,
    enabled: !!user && user.role === "admin",
  });

  // -----------------------------
  // FETCH TEAMS
  // -----------------------------
  const {
    data: teams,
    error: teamError,
    isLoading: teamLoading,
  } = useQuery({
    queryKey: ["teams"],
    queryFn: async () => (await api.get("/teams")).data,
    enabled: !!user && user.role === "admin",
  });

  // -----------------------------
  // FETCH USERS
  // -----------------------------
  const {
    data: users,
    error: usersError,
    isLoading: usersLoading,
  } = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.get("/users")).data,
    enabled: !!user && user.role === "admin",
  });

  // -----------------------------
  // GROUPINGS
  // -----------------------------

  // Users grouped by org_id (ALL users)
  const usersByOrg = useMemo(() => {
    const map = {};
    if (Array.isArray(users)) {
      for (const u of users) {
        const key = u.org_id || "none";
        (map[key] ??= []).push(u);
      }
    }
    return map;
  }, [users]);

  // Users grouped by team_id (for team cards)
  const usersByTeam = useMemo(() => {
    const map = {};
    if (Array.isArray(users)) {
      for (const u of users) {
        if (!u.team_id) continue;
        const key = u.team_id;
        (map[key] ??= []).push(u);
      }
    }
    return map;
  }, [users]);

  // Users in an org that have NO team (org-level users)
  const orgOnlyUsersByOrg = useMemo(() => {
    const map = {};
    if (Array.isArray(users)) {
      for (const u of users) {
        if (!u.org_id || u.team_id) continue; // skip if no org or has team
        (map[u.org_id] ??= []).push(u);
      }
    }
    return map;
  }, [users]);

  // Teams grouped by org_id
  const teamsByOrg = useMemo(() => {
    const map = {};
    if (Array.isArray(teams)) {
      for (const t of teams) {
        const key = t.org_id || "none";
        (map[key] ??= []).push(t);
      }
    }
    return map;
  }, [teams]);

  // -----------------------------
  // MUTATIONS
  // -----------------------------
  const createOrg = useMutation({
    mutationFn: async (payload) => (await api.post("/orgs", payload)).data,
    onSuccess: () => {
      queryClient.invalidateQueries(["orgs"]);
      setShowCreate(false);
    },
  });

  const updateOrg = useMutation({
    mutationFn: async ({ id, ...rest }) =>
      (await api.put(`/orgs/${id}`, rest)).data,
    onSuccess: () => {
      queryClient.invalidateQueries(["orgs"]);
      setEditingOrg(null);
    },
  });

  const deleteOrg = useMutation({
    mutationFn: async (orgId) => await api.delete(`/orgs/${orgId}`),
    onSuccess: () => queryClient.invalidateQueries(["orgs"]),
  });

  // -----------------------------
  // AUTH & LOADING
  // -----------------------------
  if (authLoading)
    return <div className="p-6 text-gray-400">Loading session…</div>;

  if (!user || user.role !== "admin") {
    return (
      <div className="p-6 text-red-400">
        Permission denied (role = {user?.role || "none"})
      </div>
    );
  }

  if (orgLoading || teamLoading || usersLoading) {
    return <div className="p-6 text-gray-400">Loading data…</div>;
  }

  if (orgError || teamError || usersError) {
    console.error("Org error:", orgError);
    console.error("Team error:", teamError);
    console.error("Users error:", usersError);
    return (
      <div className="p-6 text-red-400">
        Error loading data — check console & backend logs.
      </div>
    );
  }

  // -----------------------------
  // UI
  // -----------------------------
  return (
    <div className="p-6 space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl text-purple-200 font-bold">
            Organizations
          </h1>
          <p className="text-sm text-gray-400">
            Expand an organization to view its teams and users.
          </p>
        </div>

        <Button onClick={() => setShowCreate(true)} className="gap-2">
          <Plus className="w-4 h-4" />
          Create Organization
        </Button>
      </div>

      {/* ORGS TABLE + ACCORDION */}
      <div className="border border-purple-500/30 rounded-lg overflow-hidden bg-black/40">
        <table className="w-full text-left text-gray-300 text-sm">
          <thead className="border-b border-purple-500/40 bg-black/60">
            <tr>
              <th className="py-2 px-3 w-10"></th>
              <th className="py-2 px-3">Name</th>
              <th className="py-2 px-3">Description</th>
              <th className="py-2 px-3">Created</th>
              <th className="py-2 px-3 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {orgs.map((org) => {
              const isExpanded = org.id === expandedOrgId;

              const orgTeams = teamsByOrg[org.id] || [];
              const orgUsersNoTeam = orgOnlyUsersByOrg[org.id] || [];

              return (
                <Fragment key={org.id}>
                  {/* MAIN ROW */}
                  <tr
                    className="border-b border-purple-500/20 hover:bg-purple-500/10 cursor-pointer"
                    onClick={() =>
                      setExpandedOrgId(isExpanded ? null : org.id)
                    }
                  >
                    <td className="py-2 px-3 align-middle">
                      {isExpanded ? (
                        <ChevronDown className="w-4 h-4" />
                      ) : (
                        <ChevronRight className="w-4 h-4" />
                      )}
                    </td>

                    <td className="py-2 px-3 align-middle">{org.name}</td>

                    <td className="py-2 px-3 align-middle">
                      {org.description || (
                        <span className="opacity-40">none</span>
                      )}
                    </td>

                    <td className="py-2 px-3 align-middle">
                      {new Date(org.created_at).toLocaleString()}
                    </td>

                    <td
                      className="py-2 px-3 text-right align-middle"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button
                        size="icon"
                        variant="ghost"
                        className="mr-1"
                        onClick={() => setEditingOrg(org)}
                        title="Edit organization"
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                        onClick={() => {
                          if (
                            window.confirm(
                              `Delete organization "${org.name}"?`
                            )
                          ) {
                            deleteOrg.mutate(org.id);
                          }
                        }}
                        title="Delete organization"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </td>
                  </tr>

                  {/* EXPANDED ROW */}
                  {isExpanded && (
                    <tr className="bg-black/60 border-b border-purple-500/30">
                      <td colSpan={5} className="py-3 px-3">
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          {/* TEAMS PANEL */}
                          <div className="border border-purple-500/30 rounded-lg p-3 bg-black/40">
                            <div className="flex justify-between items-center mb-2">
                              <h3 className="text-sm font-semibold text-purple-200">
                                Teams in {org.name}
                              </h3>
                              <span className="text-xs text-gray-400">
                                {orgTeams.length} team
                                {orgTeams.length === 1 ? "" : "s"}
                              </span>
                            </div>

                            {orgTeams.length === 0 ? (
                              <p className="text-xs text-gray-500">
                                No teams in this organization yet.
                              </p>
                            ) : (
                              <div className="space-y-2 max-h-64 overflow-auto pr-1">
                                {orgTeams.map((team) => {
                                  const teamUsers =
                                    usersByTeam[team.id] || [];

                                  return (
                                    <div
                                      key={team.id}
                                      className="border border-purple-500/30 rounded-md p-2 bg-black/40"
                                    >
                                      <div className="flex justify-between items-center mb-1">
                                        <span className="text-xs font-semibold text-purple-200">
                                          {team.name}
                                        </span>
                                        <span className="text-[10px] text-gray-400">
                                          {teamUsers.length} user
                                          {teamUsers.length === 1
                                            ? ""
                                            : "s"}
                                        </span>
                                      </div>

                                      {teamUsers.length > 0 ? (
                                        <table className="w-full text-[11px] text-gray-300">
                                          <thead>
                                            <tr className="border-b border-purple-500/30">
                                              <th className="py-1 pr-2 text-left">
                                                Username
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
                                                className="border-b border-purple-500/10"
                                              >
                                                <td className="py-0.5 pr-2">
                                                  {u.username}
                                                </td>
                                                <td className="py-0.5 pr-2">
                                                  {u.role}
                                                </td>
                                              </tr>
                                            ))}
                                          </tbody>
                                        </table>
                                      ) : (
                                        <p className="text-[11px] text-gray-500">
                                          No users on this team yet.
                                        </p>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>

                          {/* ORG-LEVEL USERS PANEL */}
                          <div className="border border-purple-500/30 rounded-lg p-3 bg-black/40">
                            <div className="flex justify-between items-center mb-2">
                              <h3 className="text-sm font-semibold text-purple-200">
                                Org-level users in {org.name}
                              </h3>
                              <span className="text-xs text-gray-400">
                                {orgUsersNoTeam.length} user
                                {orgUsersNoTeam.length === 1 ? "" : "s"}
                              </span>
                            </div>

                            {orgUsersNoTeam.length === 0 ? (
                              <p className="text-xs text-gray-500">
                                No users directly assigned to this
                                organization.
                              </p>
                            ) : (
                              <div className="max-h-64 overflow-auto">
                                <table className="w-full text-xs text-gray-300">
                                  <thead>
                                    <tr className="border-b border-purple-500/30">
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
                                        className="border-b border-purple-500/10"
                                      >
                                        <td className="py-1 pr-2">
                                          {u.username}
                                        </td>
                                        <td className="py-1 pr-2">
                                          {u.email || (
                                            <span className="opacity-40">
                                              no email
                                            </span>
                                          )}
                                        </td>
                                        <td className="py-1 pr-2">
                                          {u.role}
                                        </td>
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
        open={showCreate}
        onOpenChange={setShowCreate}
        title="Create Organization"
        onSubmit={(data) => createOrg.mutate(data)}
      />

      {/* EDIT MODAL */}
      <OrgDialog
        open={!!editingOrg}
        onOpenChange={(isOpen) =>
          setEditingOrg(isOpen ? editingOrg : null)
        }
        title={
          editingOrg ? `Edit: ${editingOrg.name}` : "Edit Organization"
        }
        initial={editingOrg}
        onSubmit={(data) =>
          editingOrg &&
          updateOrg.mutate({ id: editingOrg.id, ...data })
        }
      />
    </div>
  );
}

// ===================================================================
// ORG DIALOG
// ===================================================================
function OrgDialog({ open, onOpenChange, title, onSubmit, initial }) {
  const [name, setName] = useState(initial?.name || "");
  const [description, setDescription] = useState(
    initial?.description || ""
  );

  useEffect(() => {
    if (initial) {
      setName(initial.name || "");
      setDescription(initial.description || "");
    } else {
      setName("");
      setDescription("");
    }
  }, [initial, open]);

  const handleSave = () => {
    if (!name.trim()) return;
    onSubmit({
      name: name.trim(),
      description: description.trim() || null,
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-gray-900 border border-purple-500/40">
        <DialogHeader>
          <DialogTitle className="text-purple-200">
            {title}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          <div>
            <label className="text-xs text-gray-300">Name</label>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="bg-black/40 border-purple-500/40 text-gray-100"
              placeholder="Organization name"
            />
          </div>

          <div>
            <label className="text-xs text-gray-300">
              Description
            </label>
            <Textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="bg-black/40 border-purple-500/40 text-gray-100"
              rows={3}
              placeholder="Optional description"
            />
          </div>
        </div>

        <DialogFooter className="flex justify-end gap-2">
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
          >
            Cancel
          </Button>
          <Button onClick={handleSave}>Save</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
