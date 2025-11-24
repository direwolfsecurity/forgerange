// src/pages/admin/Teams.jsx
import { useState, useMemo, Fragment, useEffect } from "react";
import {
  useQuery,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import { api } from "@/api/forgerange/base";
import { useAuth } from "@/context/AuthContext";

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
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";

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
export default function Teams() {
  const { user, isLoading: authLoading } = useAuth();
  const queryClient = useQueryClient();

  const [expandedTeamId, setExpandedTeamId] = useState(null);
  const [editingTeam, setEditingTeam] = useState(null);
  const [showCreate, setShowCreate] = useState(false);

  // ------------------------------------------------
  // QUERIES
  // ------------------------------------------------
  const { data: teams, error: teamError, isLoading: teamLoading } = useQuery({
    queryKey: ["teams"],
    queryFn: async () => (await api.get("/teams")).data,
    enabled: !!user && user.role === "admin",
  });

  const { data: orgs, isLoading: orgLoading } = useQuery({
    queryKey: ["orgs"],
    queryFn: async () => (await api.get("/orgs")).data,
    enabled: !!user && user.role === "admin",
  });

  const { data: users, error: usersError, isLoading: usersLoading } = useQuery({
    queryKey: ["users"],
    queryFn: async () => (await api.get("/users")).data,
    enabled: !!user && user.role === "admin",
  });

  // Group users by team_id
  const usersByTeam = useMemo(() => {
    const map = {};
    if (Array.isArray(users)) {
      for (const u of users) {
        const key = u.team_id || "none";
        if (!map[key]) map[key] = [];
        map[key].push(u);
      }
    }
    return map;
  }, [users]);

  // ------------------------------------------------
  // MUTATIONS
  // ------------------------------------------------
  const createTeam = useMutation({
    mutationFn: async (payload) => (await api.post("/teams", payload)).data,
    onSuccess: () => {
      queryClient.invalidateQueries(["teams"]);
      setShowCreate(false);
    },
  });

  const updateTeam = useMutation({
    mutationFn: async ({ id, ...rest }) =>
      (await api.put(`/teams/${id}`, rest)).data,
    onSuccess: () => {
      queryClient.invalidateQueries(["teams"]);
      setEditingTeam(null);
    },
  });

  const deleteTeam = useMutation({
    mutationFn: async (teamId) => await api.delete(`/teams/${teamId}`),
    onSuccess: () => {
      queryClient.invalidateQueries(["teams"]);
      setExpandedTeamId(null);
    },
  });

  // ------------------------------------------------
  // AUTH GUARD
  // ------------------------------------------------
  if (authLoading) return <div className="p-6 text-gray-400">Loading session…</div>;

  if (!user || user.role !== "admin")
    return <div className="p-6 text-red-400">Not enough permissions.</div>;

  // ------------------------------------------------
  // LOADING / ERROR
  // ------------------------------------------------
  if (teamLoading || orgLoading || usersLoading)
    return <div className="p-6 text-gray-400">Loading data…</div>;

  if (teamError || usersError) {
    console.error("Teams error:", teamError);
    console.error("Users error:", usersError);
    return (
      <div className="p-6 text-red-400">
        Error loading data — check console & backend logs.
      </div>
    );
  }

  // ------------------------------------------------
  // UI
  // ------------------------------------------------
  return (
    <div className="p-6 space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl text-purple-200 font-bold">Teams</h1>
          <p className="text-sm text-gray-400">Click a team to expand and view its users.</p>
        </div>
        <Button onClick={() => setShowCreate(true)} className="gap-2">
          <Plus className="w-4 h-4" />
          Create Team
        </Button>
      </div>

      {/* TEAMS TABLE */}
      <div className="border border-purple-500/30 rounded-lg overflow-hidden bg-black/40">
        <table className="w-full text-left text-gray-300 text-sm">
          <thead className="border-b border-purple-500/40 bg-black/60">
            <tr>
              <th className="py-2 px-3 w-10"></th>
              <th className="py-2 px-3">Name</th>
              <th className="py-2 px-3">Organization</th>
              <th className="py-2 px-3">Created</th>
              <th className="py-2 px-3 text-right">Actions</th>
            </tr>
          </thead>

          <tbody>
            {teams?.length > 0 ? (
              teams.map((team) => {
                const isExpanded = expandedTeamId === team.id;
                const teamUsers = usersByTeam[team.id] || [];
                const org = orgs?.find((o) => o.id === team.org_id);

                return (
                  <Fragment key={team.id}>
                    <tr
                      className="border-b border-purple-500/20 hover:bg-purple-500/10 cursor-pointer"
                      onClick={() => setExpandedTeamId(isExpanded ? null : team.id)}
                    >
                      <td className="py-2 px-3">
                        {isExpanded ? (
                          <ChevronDown className="w-4 h-4 text-purple-300" />
                        ) : (
                          <ChevronRight className="w-4 h-4 text-purple-300" />
                        )}
                      </td>

                      <td className="py-2 px-3">{team.name}</td>

                      <td className="py-2 px-3">
                        {org?.name || <span className="opacity-40">none</span>}
                      </td>

                      <td className="py-2 px-3">
                        {new Date(team.created_at).toLocaleString()}
                      </td>

                      <td
                        className="py-2 px-3 text-right"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Button
                          size="icon"
                          variant="ghost"
                          className="mr-1"
                          onClick={() => setEditingTeam(team)}
                        >
                          <Edit2 className="w-4 h-4" />
                        </Button>

                        <Button
                          size="icon"
                          variant="ghost"
                          className="text-red-400 hover:text-red-100 hover:bg-red-500/20"
                          onClick={() => {
                            if (window.confirm(`Delete team "${team.name}"?`)) {
                              deleteTeam.mutate(team.id);
                            }
                          }}
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </td>
                    </tr>

                    {/* EXPANDED USERS ROW */}
                    {isExpanded && (
                      <tr className="border-b border-purple-500/30 bg-black/60">
                        <td colSpan={5} className="py-3 px-3">
                          <div className="border border-purple-500/30 rounded-lg p-3 bg-black/40">
                            <div className="flex justify-between items-center mb-2">
                              <h3 className="text-sm font-semibold text-purple-200">
                                Users in {team.name}
                              </h3>
                              <span className="text-xs text-gray-400">
                                {teamUsers.length} user
                                {teamUsers.length === 1 ? "" : "s"}
                              </span>
                            </div>

                            {teamUsers.length > 0 ? (
                              <div className="max-h-56 overflow-auto">
                                <table className="w-full text-xs text-gray-300">
                                  <thead>
                                    <tr className="border-b border-purple-500/30">
                                      <th className="py-1 pr-2">Username</th>
                                      <th className="py-1 pr-2">Email</th>
                                      <th className="py-1 pr-2">Role</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {teamUsers.map((u) => (
                                      <tr key={u.id} className="border-b border-purple-500/10">
                                        <td className="py-1 pr-2">{u.username}</td>
                                        <td className="py-1 pr-2">
                                          {u.email || <span className="opacity-40">no email</span>}
                                        </td>
                                        <td className="py-1 pr-2">{u.role}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            ) : (
                              <p className="text-xs text-gray-500">No users assigned yet.</p>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })
            ) : (
              <tr>
                <td colSpan={5} className="py-4 text-center text-gray-500">
                  No teams found
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* CREATE MODAL */}
      <TeamDialog
        orgs={orgs}
        open={showCreate}
        onOpenChange={setShowCreate}
        title="Create Team"
        onSubmit={(payload) => createTeam.mutate(payload)}
      />

      {/* EDIT MODAL */}
      <TeamDialog
        orgs={orgs}
        open={!!editingTeam}
        onOpenChange={(isOpen) => setEditingTeam(isOpen ? editingTeam : null)}
        title={editingTeam ? `Edit Team: ${editingTeam.name}` : "Edit Team"}
        initial={editingTeam || undefined}
        onSubmit={(payload) =>
          editingTeam &&
          updateTeam.mutate({ id: editingTeam.id, ...payload })
        }
      />
    </div>
  );
}

// ===================================================================
// TEAM DIALOG (ORG DROPDOWN, CLEAN UI, POLISHED SAVE BUTTON)
// ===================================================================
function TeamDialog({ open, onOpenChange, title, onSubmit, initial, orgs }) {
  const [name, setName] = useState(initial?.name || "");
  const [orgId, setOrgId] = useState(initial?.org_id || "");

  useEffect(() => {
    if (initial) {
      setName(initial.name || "");
      setOrgId(initial.org_id || "");
    } else {
      setName("");
      setOrgId("");
    }
  }, [initial, open]);

  const handleSubmit = () => {
    if (!name.trim() || !orgId) return;
    onSubmit({ name: name.trim(), org_id: orgId });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="bg-gray-900 border border-purple-500/40">
        <DialogHeader>
          <DialogTitle className="text-purple-200">{title}</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2">
          {/* TEAM NAME */}
          <div className="space-y-1">
            <label className="text-xs text-gray-300">Team Name</label>
            <Input
              placeholder="Team name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="bg-black/40 border-purple-500/40 text-gray-100"
            />
          </div>

          {/* ORG SELECT */}
          <div className="space-y-1">
            <label className="text-xs text-gray-300">Organization</label>
            <Select value={orgId} onValueChange={setOrgId}>
              <SelectTrigger className="bg-black/40 border-purple-500/40 text-gray-100">
                <SelectValue placeholder="Select organization" />
              </SelectTrigger>

              <SelectContent
  className="bg-gray-900 border border-purple-500/40 text-gray-100 shadow-xl"
>
  {orgs?.map((org) => (
    <SelectItem
      key={org.id}
      value={org.id}
      className="text-gray-100 hover:bg-purple-500/20 hover:text-purple-100
                 focus:bg-purple-500/30 focus:text-purple-100 cursor-pointer"
    >
      {org.name}
    </SelectItem>
  ))}
</SelectContent>

            </Select>
          </div>
        </div>

        <DialogFooter className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>

          {/* Polished purple primary Save button */}
          <Button
            className="bg-purple-600 hover:bg-purple-700 text-white"
            onClick={handleSubmit}
          >
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
