import React, { useState, useEffect } from "react";
//import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Shield, Users, UserMinus, AlertCircle } from "lucide-react";
import { useToast } from "@/components/ui/use-toast";

export default function TeamManagement() {
  const [user, setUser] = useState(null);
  const [team, setTeam] = useState(null);
  
  const queryClient = useQueryClient();
  const { toast } = useToast();

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
        
        if (currentUser.team_id) {
          const teams = await base44.entities.Team.filter({ id: currentUser.team_id });
          setTeam(teams[0]);
        }
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  const { data: teamMembers = [] } = useQuery({
    queryKey: ['team-members', team?.id],
    queryFn: () => base44.entities.User.filter({ team_id: team.id }),
    enabled: !!team?.id
  });

  const removeFromTeamMutation = useMutation({
    mutationFn: (userId) => base44.entities.User.update(userId, { team_id: null }),
    onSuccess: () => {
      queryClient.invalidateQueries(['team-members']);
      toast({ title: "User removed from team" });
    },
  });

  if (!user || user.user_role !== 'team_leader') {
    return (
      <div className="min-h-screen p-6 md:p-8">
        <Card className="bg-gray-900/50 border-red-500/20 max-w-2xl mx-auto">
          <CardContent className="p-12 text-center">
            <Shield className="w-12 h-12 mx-auto mb-4 text-red-500" />
            <p className="text-gray-400">Access Denied: Team Leader role required</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!team) {
    return (
      <div className="min-h-screen p-6 md:p-8">
        <Card className="bg-gray-900/50 border-yellow-500/20 max-w-2xl mx-auto">
          <CardContent className="p-12 text-center">
            <AlertCircle className="w-12 h-12 mx-auto mb-4 text-yellow-500" />
            <p className="text-gray-400">No team assigned</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-5xl mx-auto">
        <div className="mb-8">
          <h1 className="text-4xl font-bold text-green-400 mb-2">{team.name}</h1>
          <p className="text-gray-400">Team Roster Management</p>
        </div>

        <Card className="bg-gray-900/50 border-green-500/20">
          <CardHeader>
            <CardTitle className="text-green-400 flex items-center gap-2">
              <Users className="w-5 h-5" />
              Team Members ({teamMembers.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {teamMembers.map(member => (
                <div key={member.id} className="flex justify-between items-center p-4 bg-gray-800/50 rounded-lg">
                  <div className="flex-1">
                    <h3 className="font-bold text-gray-200">
                      {member.display_name || member.full_name || member.email}
                    </h3>
                    <p className="text-sm text-gray-500">{member.email}</p>
                    <div className="flex gap-2 mt-2">
                      <Badge className="bg-blue-500/20 text-blue-400">
                        {member.user_role || 'player'}
                      </Badge>
                      {member.id === user.id && (
                        <Badge className="bg-green-500/20 text-green-400">You</Badge>
                      )}
                    </div>
                  </div>
                  
                  {member.id !== user.id && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        if (confirm(`Remove ${member.display_name || member.email} from the team?`)) {
                          removeFromTeamMutation.mutate(member.id);
                        }
                      }}
                      className="border-red-500/30 text-red-400"
                    >
                      <UserMinus className="w-4 h-4 mr-2" />
                      Remove
                    </Button>
                  )}
                </div>
              ))}

              {teamMembers.length === 0 && (
                <p className="text-center text-gray-500 py-8">No team members yet</p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
