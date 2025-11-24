import React, { useState, useEffect } from 'react';
// import { base44 } from "@/api/base44Client";
import ResourceDashboard from "../components/resources/ResourceDashboard";
import { Card, CardContent } from "@/components/ui/card";
import { Zap } from "lucide-react";

export default function Resources() {
  const [user, setUser] = useState(null);
  const [userTeam, setUserTeam] = useState(null);

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
        
        if (currentUser.team_id) {
          const teams = await base44.entities.Team.filter({ id: currentUser.team_id });
          setUserTeam(teams[0]);
        }
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  if (!userTeam) {
    return (
      <div className="min-h-screen p-6 md:p-8">
        <div className="max-w-5xl mx-auto">
          <div className="mb-8 relative">
            <div className="absolute inset-0 bg-gradient-to-r from-yellow-500/20 to-orange-500/20 blur-3xl -z-10"></div>
            <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-yellow-400 to-orange-400 mb-2">
              Resources
            </h1>
            <p className="text-gray-400 text-lg">Manage your infrastructure and resources</p>
          </div>

          <Card className="bg-gray-900/50 border-yellow-500/20">
            <CardContent className="p-12 text-center">
              <Zap className="w-12 h-12 mx-auto mb-4 text-yellow-500 opacity-50" />
              <p className="text-gray-400">You need to join a team to access resource management</p>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-yellow-500/20 to-orange-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-yellow-400 to-orange-400 mb-2">
            Resources
          </h1>
          <p className="text-gray-400 text-lg">Control infrastructure, generate resources, and dominate the competition</p>
        </div>

        <ResourceDashboard team={userTeam} />
      </div>
    </div>
  );
}
