import React from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Trophy, TrendingUp } from "lucide-react";
import { motion } from "framer-motion";
import { Skeleton } from "@/components/ui/skeleton";

export default function MiniLeaderboard({ teams, isLoading }) {
  const topTeams = teams.slice(0, 5);

  return (
    <Card className="bg-gray-900/50 border-green-500/20 backdrop-blur-sm">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="flex items-center gap-2 text-green-400">
          <Trophy className="w-5 h-5" />
          Top 5 Teams
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        {isLoading ? (
          <div className="space-y-4">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="flex items-center gap-3">
                <Skeleton className="w-8 h-8 rounded-full bg-gray-800" />
                <div className="flex-1">
                  <Skeleton className="h-4 w-32 bg-gray-800 mb-1" />
                  <Skeleton className="h-3 w-20 bg-gray-800" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-4">
            {topTeams.map((team, index) => (
              <motion.div
                key={team.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.1 }}
                className="flex items-center gap-3 p-2 rounded-lg hover:bg-green-500/5 transition-colors"
              >
                <div className={`w-8 h-8 rounded-full flex items-center justify-center font-bold text-sm ${
                  index === 0 ? 'bg-yellow-500/20 text-yellow-400' :
                  index === 1 ? 'bg-gray-400/20 text-gray-300' :
                  index === 2 ? 'bg-orange-500/20 text-orange-400' :
                  'bg-green-500/10 text-green-400'
                }`}>
                  {index + 1}
                </div>
                <div className="flex-1">
                  <p className="font-medium text-gray-200">{team.name}</p>
                  <p className="text-sm text-gray-500">{team.challenges_solved?.length || 0} solves</p>
                </div>
                <div className="text-right">
                  <p className="font-bold text-green-400">{team.total_points}</p>
                  <p className="text-xs text-gray-500">pts</p>
                </div>
              </motion.div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}