import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Building, Users, Shield, Plus, Edit, Trash2, UserPlus } from "lucide-react";
import { useToast } from "@/components/ui/use-toast";

export default function OrgManagement() {
  const [user, setUser] = useState(null);
  const [org, setOrg] = useState(null);
  const [editingTeam, setEditingTeam] = useState(null);
  const [teamForm, setTeamForm] = useState({ name: '', league_id: '' });
  
  const queryClient = useQueryClient();
  const { toast } = useToast();

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
        
        if (currentUser.organization_id) {
          const orgs = await base44.entities.Organization.filter({ id: currentUser.organization_id });
          setOrg(orgs[0]);
        }
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  const { data: teams = [] } = useQuery({
    queryKey: ['org-teams', org?.id],
    queryFn: () => base44.entities.Team.filter({ organization_id: org.id }),
    enabled: !!org?.id
  });

  const { data: orgUsers = [] } = useQuery({
    queryKey: ['org-users', org?.id],
    queryFn: () => base44.entities.User.filter({ organization_id: org.id }),
    enabled: !!org?.id
  });

  const { data: allUsers = [] } = useQuery({
    queryKey: ['all-users'],
    queryFn: () => base44.entities.User.list(),
  });

  const { data: leagues = [] } = useQuery({
    queryKey: ['leagues'],
    queryFn: () => base44.entities.League.list(),
  });

  const createTeamMutation = useMutation({
    mutationFn: (data) => base44.entities.Team.create({ ...data, organization_id: org.id }),
    onSuccess: () => {
      queryClient.invalidateQueries(['org-teams']);
      setTeamForm({ name: '', league_id: '' });
      setEditingTeam(null);
      toast({ title: "Team created successfully" });
    },
  });

  const updateTeamMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Team.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['org-teams']);
      setTeamForm({ name: '', league_id: '' });
      setEditingTeam(null);
      toast({ title: "Team updated successfully" });
    },
  });

  const deleteTeamMutation = useMutation({
    mutationFn: (id) => base44.entities.Team.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['org-teams']);
      toast({ title: "Team deleted successfully" });
    },
  });

  const updateUserRoleMutation = useMutation({
    mutationFn: ({ userId, role }) => base44.entities.User.update(userId, { user_role: role }),
    onSuccess: () => {
      queryClient.invalidateQueries(['org-users']);
      toast({ title: "User role updated" });
    },
  });

  const assignUserToTeamMutation = useMutation({
    mutationFn: ({ userId, teamId }) => base44.entities.User.update(userId, { team_id: teamId }),
    onSuccess: () => {
      queryClient.invalidateQueries(['org-users']);
      toast({ title: "User assigned to team" });
    },
  });

  const addUserToOrgMutation = useMutation({
    mutationFn: ({ userId }) => base44.entities.User.update(userId, { organization_id: org.id }),
    onSuccess: () => {
      queryClient.invalidateQueries(['org-users']);
      toast({ title: "User added to organization" });
    },
  });

  if (!user || user.user_role !== 'org_leader') {
    return (
      <div className="min-h-screen p-6 md:p-8">
        <Card className="bg-gray-900/50 border-red-500/20 max-w-2xl mx-auto">
          <CardContent className="p-12 text-center">
            <Shield className="w-12 h-12 mx-auto mb-4 text-red-500" />
            <p className="text-gray-400">Access Denied: Organization Leader role required</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!org) {
    return (
      <div className="min-h-screen p-6 md:p-8">
        <Card className="bg-gray-900/50 border-yellow-500/20 max-w-2xl mx-auto">
          <CardContent className="p-12 text-center">
            <Building className="w-12 h-12 mx-auto mb-4 text-yellow-500" />
            <p className="text-gray-400">No organization assigned</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  const handleTeamSubmit = (e) => {
    e.preventDefault();
    if (editingTeam) {
      updateTeamMutation.mutate({ id: editingTeam.id, data: teamForm });
    } else {
      createTeamMutation.mutate(teamForm);
    }
  };

  const getUsersInTeam = (teamId) => orgUsers.filter(u => u.team_id === teamId);
  const getUnassignedUsers = () => allUsers.filter(u => !u.organization_id);

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8">
          <div className="flex items-center gap-3 mb-2">
            {org.logo_url && (
              <img src={org.logo_url} alt={org.name} className="w-12 h-12 rounded" />
            )}
            <div>
              <h1 className="text-4xl font-bold text-green-400">{org.name}</h1>
              <p className="text-gray-400">Organization Management</p>
            </div>
          </div>
        </div>

        <Tabs defaultValue="teams" className="space-y-6">
          <TabsList className="bg-gray-900/50 border border-green-500/20">
            <TabsTrigger value="teams">Teams</TabsTrigger>
            <TabsTrigger value="users">Users</TabsTrigger>
            <TabsTrigger value="add-users">Add Users</TabsTrigger>
          </TabsList>

          <TabsContent value="teams" className="space-y-6">
            {/* Create Team Form */}
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardHeader>
                <CardTitle className="text-green-400">
                  {editingTeam ? 'Edit Team' : 'Create Team'}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleTeamSubmit} className="space-y-4">
                  <div className="grid md:grid-cols-2 gap-4">
                    <div>
                      <Label className="text-gray-300">Team Name *</Label>
                      <Input
                        value={teamForm.name}
                        onChange={(e) => setTeamForm({...teamForm, name: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200"
                        required
                      />
                    </div>
                    <div>
                      <Label className="text-gray-300">League</Label>
                      <Select value={teamForm.league_id} onValueChange={(v) => setTeamForm({...teamForm, league_id: v})}>
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectValue placeholder="Select league" />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20">
                          {leagues.map(league => (
                            <SelectItem key={league.id} value={league.id}>{league.name}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  <div className="flex gap-3">
                    <Button type="submit" className="bg-green-600 hover:bg-green-700">
                      {editingTeam ? 'Update' : 'Create'} Team
                    </Button>
                    {editingTeam && (
                      <Button type="button" variant="outline" onClick={() => {
                        setEditingTeam(null);
                        setTeamForm({ name: '', league_id: '' });
                      }}>
                        Cancel
                      </Button>
                    )}
                  </div>
                </form>
              </CardContent>
            </Card>

            {/* Teams List */}
            <div className="grid gap-4">
              {teams.map(team => {
                const teamUsers = getUsersInTeam(team.id);
                const teamLeaders = teamUsers.filter(u => u.user_role === 'team_leader');

                return (
                  <Card key={team.id} className="bg-gray-900/50 border-green-500/20">
                    <CardContent className="p-6">
                      <div className="flex justify-between items-start">
                        <div className="flex-1">
                          <h3 className="font-bold text-xl text-gray-200 mb-2">{team.name}</h3>
                          <div className="space-y-2">
                            <div className="flex items-center gap-2">
                              <Users className="w-4 h-4 text-gray-500" />
                              <span className="text-sm text-gray-400">
                                {teamUsers.length} members
                              </span>
                            </div>
                            {teamLeaders.length > 0 && (
                              <div className="flex items-start gap-2">
                                <Shield className="w-4 h-4 text-green-500 mt-0.5" />
                                <div className="text-sm">
                                  <p className="text-gray-500">Team Leaders:</p>
                                  {teamLeaders.map(l => (
                                    <p key={l.id} className="text-gray-300">
                                      {l.display_name || l.full_name || l.email}
                                    </p>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        </div>
                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => {
                              setEditingTeam(team);
                              setTeamForm({ name: team.name, league_id: team.league_id || '' });
                            }}
                            className="border-green-500/30"
                          >
                            <Edit className="w-4 h-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => {
                              if (confirm(`Delete team ${team.name}?`)) {
                                deleteTeamMutation.mutate(team.id);
                              }
                            }}
                            className="border-red-500/30 text-red-400"
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </TabsContent>

          <TabsContent value="users" className="space-y-6">
            <div className="grid gap-4">
              {orgUsers.map(u => (
                <Card key={u.id} className="bg-gray-900/50 border-green-500/20">
                  <CardContent className="p-6">
                    <div className="flex justify-between items-start">
                      <div className="flex-1">
                        <h3 className="font-bold text-lg text-gray-200">
                          {u.display_name || u.full_name || u.email}
                        </h3>
                        <p className="text-sm text-gray-500">{u.email}</p>
                        <div className="flex gap-2 mt-2">
                          <Badge className="bg-blue-500/20 text-blue-400">
                            {u.user_role || 'player'}
                          </Badge>
                          {u.team_id && (
                            <Badge variant="outline">
                              {teams.find(t => t.id === u.team_id)?.name || 'Unknown Team'}
                            </Badge>
                          )}
                        </div>
                      </div>
                      <div className="flex gap-2">
                        <Select value={u.user_role || 'player'} onValueChange={(role) => updateUserRoleMutation.mutate({ userId: u.id, role })}>
                          <SelectTrigger className="w-40 bg-gray-800 border-green-500/20 text-gray-200">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent className="bg-gray-800">
                            <SelectItem value="player">Player</SelectItem>
                            <SelectItem value="team_leader">Team Leader</SelectItem>
                            <SelectItem value="org_leader">Org Leader</SelectItem>
                          </SelectContent>
                        </Select>
                        <Select value={u.team_id || ''} onValueChange={(teamId) => assignUserToTeamMutation.mutate({ userId: u.id, teamId })}>
                          <SelectTrigger className="w-48 bg-gray-800 border-green-500/20 text-gray-200">
                            <SelectValue placeholder="Assign to team" />
                          </SelectTrigger>
                          <SelectContent className="bg-gray-800">
                            <SelectItem value={null}>No team</SelectItem>
                            {teams.map(team => (
                              <SelectItem key={team.id} value={team.id}>{team.name}</SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          </TabsContent>

          <TabsContent value="add-users">
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardHeader>
                <CardTitle className="text-green-400 flex items-center gap-2">
                  <UserPlus className="w-5 h-5" />
                  Add Users to Organization
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {getUnassignedUsers().map(u => (
                    <div key={u.id} className="flex justify-between items-center p-3 bg-gray-800/50 rounded">
                      <div>
                        <p className="font-medium text-gray-200">{u.display_name || u.full_name || u.email}</p>
                        <p className="text-sm text-gray-500">{u.email}</p>
                      </div>
                      <Button
                        onClick={() => addUserToOrgMutation.mutate({ userId: u.id })}
                        size="sm"
                        className="bg-green-600 hover:bg-green-700"
                      >
                        <Plus className="w-4 h-4 mr-1" />
                        Add to {org.name}
                      </Button>
                    </div>
                  ))}
                  {getUnassignedUsers().length === 0 && (
                    <p className="text-center text-gray-500 py-8">No unassigned users</p>
                  )}
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
