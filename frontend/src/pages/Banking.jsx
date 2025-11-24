import React, { useState, useEffect } from 'react';
// import { base44 } from "@/api/base44Client";
import BankingDashboard from "../components/banking/BankingDashboard";

export default function Banking() {
  const [user, setUser] = useState(null);
  const [userTeam, setUserTeam] = useState(null);

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
        
        if (currentUser.team_id) {
          const team = await base44.entities.Team.filter({ id: currentUser.team_id });
          setUserTeam(team[0]);
        }
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-5xl mx-auto">
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-green-500/20 to-cyan-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-green-400 to-cyan-400 mb-2">
            Banking
          </h1>
          <p className="text-gray-400 text-lg">Manage your team's finances</p>
        </div>

        <BankingDashboard team={userTeam} />
      </div>
    </div>
  );
}
