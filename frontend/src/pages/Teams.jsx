import React, { useState, useEffect } from "react";
//import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Users, Plus, UserCheck, Trophy, LogOut } from "lucide-react";
import { motion } from "framer-motion";
import { Alert, AlertDescription } from "@/components/ui/alert";

export default function Teams() {
  const [user, setUser] = useState(null);
  const [newTeamName, setNewTeamName] = useState('');
  const [showCreateForm, setShowCreateForm] = useState(false);
  
  const queryClient = useQueryClient();

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  const { data: teams = [], isLoading } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list('-total_points'),
  });

  const { data: allUsers = [] } = useQuery({
    queryKey: ['users'],
    queryFn: () => base44.entities.User.list(),
  });

  const createTeamMutation = useMutation({
    mutationFn: async (teamName) => {
      const team = await base44.entities.Team.create({
        name: teamName,
        total_points: 0,
        challenges_solved: []
      });
      
      await base44.auth.updateMe({ team_id: team.id });
      return team;
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['teams']);
      queryClient.invalidateQueries(['users']);
      setNewTeamName('');
      setShowCreateForm(false);
      window.location.reload();
    },
  });

  const joinTeamMutation = useMutation({
    mutationFn: async (teamId) => {
      await base44.auth.updateMe({ team_id: teamId });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['users']);
      window.location.reload();
    },
  });

  const leaveTeamMutation = useMutation({
    mutationFn: async () => {
      await base44.auth.updateMe({ team_id: null });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['users']);
      window.location.reload();
    },
  });

  const getTeamMembers = (teamId) => {
    return allUsers.filter(u => u.team_id === teamId);
  };

  const userTeam = teams.find(t => t.id === user?.team_id);

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-purple-500/20 to-pink-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-purple-400 to-pink-400 mb-2">
            Teams
          </h1>
          <p className="text-gray-400 text-lg">Join or create your team</p>
        </div>

        {/* User Team Status */}
        {user && (
          <Card className="mb-8 bg-gray-900/50 border-green-500/20">
            <CardContent className="p-6">
              {userTeam ? (
                <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
                  <div>
                    <p className="text-sm text-gray-400 mb-1">Your Team</p>
                    <h3 className="text-2xl font-bold text-green-400">{userTeam.name}</h3>
                    <div className="flex gap-3 mt-2">
                      <Badge className="bg-green-500/20 text-green-400">
                        {getTeamMembers(userTeam.id).length} members
                      </Badge>
                      <Badge className="bg-blue-500/20 text-blue-400">
                        {userTeam.total_points} points
                      </Badge>
                    </div>
                  </div>
                  <Button
                    variant="outline"
                    onClick={() => leaveTeamMutation.mutate()}
                    className="text-red-400 border-red-500/30 hover:bg-red-500/10"
                    disabled={leaveTeamMutation.isPending}
                  >
                    <LogOut className="w-4 h-4 mr-2" />
                    Leave Team
                  </Button>
                </div>
              ) : (
                <div className="text-center py-4">
                  <p className="text-gray-400 mb-4">You're not part of any team yet</p>
                  <Button
                    onClick={() => setShowCreateForm(!showCreateForm)}
                    className="bg-green-600 hover:bg-green-700"
                  >
                    <Plus className="w-4 h-4 mr-2" />
                    Create New Team
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {/* Create Team Form */}
        {showCreateForm && !userTeam && (
          <motion.div
            initial={{ opacity: 0, y: -20 }}
            animate={{ opacity: 1, y: 0 }}
          >
            <Card className="mb-8 bg-gray-900/50 border-green-500/20">
              <CardHeader>
                <CardTitle className="text-green-400">Create New Team</CardTitle>
              </CardHeader>
              <CardContent>
                <form onSubmit={(e) => {
                  e.preventDefault();
                  if (newTeamName.trim()) {
                    createTeamMutation.mutate(newTeamName);
                  }
                }} className="space-y-4">
                  <Input
                    placeholder="Team name"
                    value={newTeamName}
                    onChange={(e) => setNewTeamName(e.target.value)}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                  <div className="flex gap-3">
                    <Button
                      type="submit"
                      className="bg-green-600 hover:bg-green-700"
                      disabled={createTeamMutation.isPending || !newTeamName.trim()}
                    >
                      Create Team
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        setShowCreateForm(false);
                        setNewTeamName('');
                      }}
                      className="border-gray-600"
                    >
                      Cancel
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          </motion.div>
        )}

        {/* Teams List */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {teams.map((team, index) => {
            const members = getTeamMembers(team.id);
            const isUserTeam = team.id === user?.team_id;
            
            return (
              <motion.div
                key={team.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.05 }}
              >
                <Card className={`bg-gray-900/50 border transition-all duration-300 hover:border-green-500/40 ${
                  isUserTeam ? 'border-green-500/40' : 'border-green-500/20'
                }`}>
                  <CardHeader className="border-b border-green-500/10">
                    <div className="flex justify-between items-start">
                      <CardTitle className="text-xl text-gray-200">{team.name}</CardTitle>
                      {isUserTeam && (
                        <Badge className="bg-green-500/20 text-green-400">Your Team</Badge>
                      )}
                    </div>
                  </CardHeader>
                  <CardContent className="p-6">
                    <div className="space-y-4">
                      <div className="flex items-center justify-between text-sm">
                        <div className="flex items-center gap-2 text-gray-400">
                          <Users className="w-4 h-4" />
                          <span>{members.length} members</span>
                        </div>
                        <div className="flex items-center gap-2 text-green-400">
                          <Trophy className="w-4 h-4" />
                          <span className="font-bold">{team.total_points} pts</span>
                        </div>
                      </div>

                      {/* Team Members */}
                      <div>
                        <p className="text-xs text-gray-500 mb-2">Members:</p>
                        <div className="space-y-1">
                          {members.slice(0, 3).map(member => (
                            <div key={member.id} className="flex items-center gap-2 text-sm text-gray-400">
                              <UserCheck className="w-3 h-3" />
                              <span>{member.display_name || member.full_name || member.email}</span>
                            </div>
                          ))}
                          {members.length > 3 && (
                            <p className="text-xs text-gray-600">+{members.length - 3} more</p>
                          )}
                          {members.length === 0 && (
                            <p className="text-xs text-gray-600">No members yet</p>
                          )}
                        </div>
                      </div>

                      {!isUserTeam && !userTeam && (
                        <Button
                          className="w-full bg-green-600 hover:bg-green-700"
                          onClick={() => joinTeamMutation.mutate(team.id)}
                          disabled={joinTeamMutation.isPending}
                        >
                          <Plus className="w-4 h-4 mr-2" />
                          Join Team
                        </Button>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </motion.div>
            );
          })}
        </div>

        {teams.length === 0 && !isLoading && (
          <div className="text-center py-12">
            <p className="text-gray-500 text-lg">No teams created yet</p>
          </div>
        )}
      </div>
    </div>
  );
}
