import React from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent } from "@/components/ui/card";
import { Trophy, Medal, Award, TrendingUp } from "lucide-react";
import { motion } from "framer-motion";
import { Skeleton } from "@/components/ui/skeleton";

export default function Leaderboard() {
  const { data: teams = [], isLoading } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list('-total_points'),
  });

  const getRankIcon = (index) => {
    if (index === 0) return <Trophy className="w-6 h-6 text-yellow-400" />;
    if (index === 1) return <Medal className="w-6 h-6 text-gray-300" />;
    if (index === 2) return <Award className="w-6 h-6 text-orange-400" />;
    return null;
  };

  const getRankBadge = (index) => {
    if (index === 0) return "bg-gradient-to-r from-yellow-500/20 to-yellow-600/20 border-yellow-500/40";
    if (index === 1) return "bg-gradient-to-r from-gray-400/20 to-gray-500/20 border-gray-400/40";
    if (index === 2) return "bg-gradient-to-r from-orange-500/20 to-orange-600/20 border-orange-500/40";
    return "bg-gray-900/50 border-green-500/20";
  };

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-5xl mx-auto">
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-yellow-500/20 to-orange-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-yellow-400 to-orange-400 mb-2">
            Leaderboard
          </h1>
          <p className="text-gray-400 text-lg">Live competition rankings</p>
        </div>

        {/* Top 3 Podium */}
        {!isLoading && teams.length >= 3 && (
          <div className="grid grid-cols-3 gap-4 mb-8 max-w-3xl mx-auto">
            {/* 2nd Place */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2 }}
              className="mt-8"
            >
              <Card className="bg-gradient-to-b from-gray-400/10 to-gray-600/10 border-gray-400/30">
                <CardContent className="p-6 text-center">
                  <Medal className="w-12 h-12 mx-auto mb-3 text-gray-300" />
                  <h3 className="font-bold text-lg text-gray-200 mb-1">{teams[1]?.name}</h3>
                  <p className="text-3xl font-bold text-gray-300 mb-1">{teams[1]?.total_points}</p>
                  <p className="text-sm text-gray-500">points</p>
                  <p className="text-xs text-gray-600 mt-2">{teams[1]?.challenges_solved?.length || 0} solves</p>
                </CardContent>
              </Card>
            </motion.div>

            {/* 1st Place */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1 }}
            >
              <Card className="bg-gradient-to-b from-yellow-400/20 to-yellow-600/20 border-yellow-400/40 relative">
                <div className="absolute -top-4 left-1/2 transform -translate-x-1/2">
                  <div className="bg-yellow-500 text-black text-xs font-bold px-3 py-1 rounded-full">
                    #1
                  </div>
                </div>
                <CardContent className="p-6 text-center">
                  <Trophy className="w-16 h-16 mx-auto mb-3 text-yellow-400" />
                  <h3 className="font-bold text-xl text-yellow-400 mb-1">{teams[0]?.name}</h3>
                  <p className="text-4xl font-bold text-yellow-400 mb-1">{teams[0]?.total_points}</p>
                  <p className="text-sm text-gray-500">points</p>
                  <p className="text-xs text-gray-600 mt-2">{teams[0]?.challenges_solved?.length || 0} solves</p>
                </CardContent>
              </Card>
            </motion.div>

            {/* 3rd Place */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.3 }}
              className="mt-16"
            >
              <Card className="bg-gradient-to-b from-orange-400/10 to-orange-600/10 border-orange-400/30">
                <CardContent className="p-6 text-center">
                  <Award className="w-10 h-10 mx-auto mb-3 text-orange-400" />
                  <h3 className="font-bold text-lg text-gray-200 mb-1">{teams[2]?.name}</h3>
                  <p className="text-2xl font-bold text-orange-400 mb-1">{teams[2]?.total_points}</p>
                  <p className="text-sm text-gray-500">points</p>
                  <p className="text-xs text-gray-600 mt-2">{teams[2]?.challenges_solved?.length || 0} solves</p>
                </CardContent>
              </Card>
            </motion.div>
          </div>
        )}

        {/* Full Rankings */}
        <Card className="bg-gray-900/50 border-green-500/20 backdrop-blur-sm">
          <CardContent className="p-6">
            <h2 className="text-xl font-bold text-green-400 mb-6 flex items-center gap-2">
              <TrendingUp className="w-5 h-5" />
              All Teams
            </h2>
            
            {isLoading ? (
              <div className="space-y-4">
                {[...Array(10)].map((_, i) => (
                  <div key={i} className="flex items-center gap-4 p-4 rounded-lg">
                    <Skeleton className="w-12 h-12 rounded-full bg-gray-800" />
                    <div className="flex-1">
                      <Skeleton className="h-5 w-40 bg-gray-800 mb-2" />
                      <Skeleton className="h-4 w-24 bg-gray-800" />
                    </div>
                    <Skeleton className="h-6 w-16 bg-gray-800" />
                  </div>
                ))}
              </div>
            ) : (
              <div className="space-y-3">
                {teams.map((team, index) => (
                  <motion.div
                    key={team.id}
                    initial={{ opacity: 0, x: -20 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: index * 0.05 }}
                    className={`flex items-center gap-4 p-4 rounded-lg border transition-all duration-300 hover:scale-[1.02] ${getRankBadge(index)}`}
                  >
                    <div className="flex items-center gap-3">
                      {getRankIcon(index) || (
                        <div className="w-12 h-12 rounded-full bg-green-500/10 border border-green-500/20 flex items-center justify-center">
                          <span className="text-lg font-bold text-green-400">#{index + 1}</span>
                        </div>
                      )}
                    </div>
                    
                    <div className="flex-1">
                      <h3 className="font-bold text-lg text-gray-200">{team.name}</h3>
                      <p className="text-sm text-gray-500">
                        {team.challenges_solved?.length || 0} challenges solved
                      </p>
                    </div>
                    
                    <div className="text-right">
                      <p className="text-2xl font-bold text-green-400">{team.total_points}</p>
                      <p className="text-xs text-gray-500">points</p>
                    </div>
                  </motion.div>
                ))}
              </div>
            )}

            {teams.length === 0 && !isLoading && (
              <p className="text-center text-gray-500 py-8">No teams registered yet</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
