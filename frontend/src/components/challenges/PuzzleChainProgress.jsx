import React, { useState, useEffect } from 'react';
//import { base44 } from "@/api/base44Client";
import { useQuery } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { CheckCircle2, Circle, Lock, Clock, Trophy, DollarSign, Zap } from "lucide-react";
import { motion } from "framer-motion";
import { formatDistanceToNow } from "date-fns";

export default function PuzzleChainProgress({ chain, teamId, userId }) {
  const [timeRemaining, setTimeRemaining] = useState(null);
  
  const { data: progress } = useQuery({
    queryKey: ['puzzle-chain-progress', chain.id, teamId, userId],
    queryFn: async () => {
      const filter = teamId ? { chain_id: chain.id, team_id: teamId } : { chain_id: chain.id, user_id: userId };
      const progressRecords = await base44.entities.PuzzleChainProgress.filter(filter);
      return progressRecords[0] || null;
    },
    refetchInterval: 5000,
  });

  const { data: challenges = [] } = useQuery({
    queryKey: ['challenges'],
    queryFn: () => base44.entities.Challenge.list(),
  });

  const { data: targets = [] } = useQuery({
    queryKey: ['targets'],
    queryFn: () => base44.entities.Target.list(),
  });

  useEffect(() => {
    if (!progress?.started_at || !chain.time_limit_minutes) return;

    const updateTimer = () => {
      const startTime = new Date(progress.started_at);
      const endTime = new Date(startTime.getTime() + chain.time_limit_minutes * 60000);
      const now = new Date();
      const remaining = endTime - now;

      if (remaining <= 0) {
        setTimeRemaining(0);
      } else {
        setTimeRemaining(remaining);
      }
    };

    updateTimer();
    const interval = setInterval(updateTimer, 1000);
    return () => clearInterval(interval);
  }, [progress, chain.time_limit_minutes]);

  const getItemDetails = (item) => {
    if (item.item_type === 'challenge') {
      return challenges.find(c => c.id === item.item_id);
    } else {
      return targets.find(t => t.id === item.item_id);
    }
  };

  const isItemCompleted = (itemId) => {
    return progress?.completed_items?.some(ci => ci.item_id === itemId) || false;
  };

  const isItemLocked = (index) => {
    if (!chain.requires_sequential) return false;
    if (index === 0) return false;
    const previousItem = chain.chain_items[index - 1];
    return !isItemCompleted(previousItem.item_id);
  };

  const completionPercentage = progress
    ? Math.round((progress.completed_items?.length || 0) / (chain.chain_items?.length || 1) * 100)
    : 0;

  const formatTime = (ms) => {
    const totalSeconds = Math.floor(ms / 1000);
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;
    
    if (hours > 0) {
      return `${hours}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    }
    return `${minutes}:${seconds.toString().padStart(2, '0')}`;
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <div className="flex justify-between items-start">
          <div>
            <CardTitle className="flex items-center gap-3 text-green-400 mb-2">
              <span className="text-2xl">{chain.icon}</span>
              {chain.name}
            </CardTitle>
            <p className="text-gray-400 text-sm">{chain.description}</p>
          </div>
          <div className="text-right">
            {progress?.is_completed ? (
              <Badge className="bg-green-500/20 text-green-400 text-lg px-4 py-2">
                ✓ Completed
              </Badge>
            ) : timeRemaining !== null && timeRemaining > 0 ? (
              <div className="text-right">
                <div className="flex items-center gap-2 text-yellow-400">
                  <Clock className="w-4 h-4" />
                  <span className="text-2xl font-mono font-bold">
                    {formatTime(timeRemaining)}
                  </span>
                </div>
                <p className="text-xs text-gray-500 mt-1">Time Remaining</p>
              </div>
            ) : chain.time_limit_minutes > 0 && !progress?.started_at ? (
              <div className="text-gray-400">
                <Clock className="w-6 h-6 mx-auto mb-1" />
                <p className="text-xs">{chain.time_limit_minutes} min limit</p>
              </div>
            ) : null}
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-6">
        {/* Progress Bar */}
        <div className="mb-6">
          <div className="flex justify-between items-center mb-2">
            <span className="text-sm text-gray-400">Overall Progress</span>
            <span className="text-sm font-bold text-green-400">{completionPercentage}%</span>
          </div>
          <Progress value={completionPercentage} className="h-3 bg-gray-800" />
        </div>

        {/* Rewards */}
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="text-center p-3 bg-gray-800/50 rounded-lg border border-green-500/10">
            <Trophy className="w-6 h-6 mx-auto mb-1 text-yellow-400" />
            <p className="text-lg font-bold text-gray-200">{chain.total_points}</p>
            <p className="text-xs text-gray-500">Points</p>
          </div>
          {chain.bonus_points > 0 && (
            <div className="text-center p-3 bg-gray-800/50 rounded-lg border border-yellow-500/20">
              <Zap className="w-6 h-6 mx-auto mb-1 text-yellow-400" />
              <p className="text-lg font-bold text-yellow-400">+{chain.bonus_points}</p>
              <p className="text-xs text-gray-500">Bonus</p>
            </div>
          )}
          {chain.total_dollar_value > 0 && (
            <div className="text-center p-3 bg-gray-800/50 rounded-lg border border-green-500/20">
              <DollarSign className="w-6 h-6 mx-auto mb-1 text-green-400" />
              <p className="text-lg font-bold text-green-400">${chain.total_dollar_value}</p>
              <p className="text-xs text-gray-500">Reward</p>
            </div>
          )}
        </div>

        {/* Chain Items */}
        <div className="space-y-3">
          {chain.chain_items?.map((item, index) => {
            const details = getItemDetails(item);
            const isCompleted = isItemCompleted(item.item_id);
            const isLocked = isItemLocked(index);
            const completedItem = progress?.completed_items?.find(ci => ci.item_id === item.item_id);

            return (
              <motion.div
                key={index}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.1 }}
                className={`p-4 rounded-lg border transition-all ${
                  isCompleted 
                    ? 'bg-green-500/10 border-green-500/30' 
                    : isLocked
                    ? 'bg-gray-800/30 border-gray-700/30 opacity-50'
                    : 'bg-gray-800/50 border-green-500/20 hover:border-green-500/40'
                }`}
              >
                <div className="flex items-center gap-4">
                  <div className="flex-shrink-0">
                    {isCompleted ? (
                      <CheckCircle2 className="w-8 h-8 text-green-400" />
                    ) : isLocked ? (
                      <Lock className="w-8 h-8 text-gray-600" />
                    ) : (
                      <Circle className="w-8 h-8 text-gray-500" />
                    )}
                  </div>

                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-bold text-gray-200">
                        Step {index + 1}: {details?.name || 'Unknown'}
                      </span>
                      <Badge variant="outline" className="text-xs">
                        {item.item_type}
                      </Badge>
                      {item.time_limit_minutes > 0 && (
                        <Badge className="bg-yellow-500/20 text-yellow-400 text-xs">
                          <Clock className="w-3 h-3 mr-1" />
                          {item.time_limit_minutes}min
                        </Badge>
                      )}
                    </div>
                    
                    {item.unlock_hint && !isLocked && !isCompleted && (
                      <p className="text-sm text-cyan-400 mt-1">💡 {item.unlock_hint}</p>
                    )}
                    
                    {isCompleted && completedItem && (
                      <p className="text-xs text-gray-500 mt-1">
                        Completed {formatDistanceToNow(new Date(completedItem.completed_at))} ago
                        {completedItem.time_taken_minutes && ` • Took ${completedItem.time_taken_minutes} minutes`}
                      </p>
                    )}
                    
                    {isLocked && (
                      <p className="text-xs text-gray-600 mt-1">
                        🔒 Complete the previous step to unlock
                      </p>
                    )}
                  </div>
                </div>
              </motion.div>
            );
          })}
        </div>

        {/* Completion Message */}
        {progress?.is_completed && chain.completion_message && (
          <motion.div
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            className="mt-6 p-4 bg-green-500/10 border border-green-500/30 rounded-lg text-center"
          >
            <p className="text-green-400 font-semibold">{chain.completion_message}</p>
            {progress.earned_bonus && (
              <p className="text-yellow-400 text-sm mt-2">🎉 Bonus points earned for speed!</p>
            )}
          </motion.div>
        )}
      </CardContent>
    </Card>
  );
}
