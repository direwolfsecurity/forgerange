
import React from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Flag, Users, Lightbulb } from "lucide-react";
import { motion } from "framer-motion";

const categoryColors = {
  web: "bg-blue-500/20 text-blue-400 border-blue-500/30",
  crypto: "bg-purple-500/20 text-purple-400 border-purple-500/30",
  forensics: "bg-green-500/20 text-green-400 border-green-500/30",
  pwn: "bg-red-500/20 text-red-400 border-red-500/30",
  reverse: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
  misc: "bg-gray-500/20 text-gray-400 border-gray-500/30"
};

const difficultyColors = {
  easy: "bg-green-500/20 text-green-400",
  medium: "bg-yellow-500/20 text-yellow-400",
  hard: "bg-orange-500/20 text-orange-400",
  insane: "bg-red-500/20 text-red-400"
};

export default function ChallengeCard({ challenge, onClick, isSolved, index }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05 }}
    >
      <Card 
        className={`bg-gray-900/50 border hover:border-green-500/40 transition-all duration-300 cursor-pointer relative overflow-hidden ${
          isSolved ? 'border-green-500/40' : 'border-green-500/20'
        }`}
        onClick={onClick}
      >
        {isSolved && (
          <div className="absolute top-0 right-0 w-20 h-20 bg-green-500/10 blur-2xl"></div>
        )}
        <CardHeader className="border-b border-green-500/10">
          <div className="flex justify-between items-start">
            <CardTitle className="text-lg text-gray-200">{challenge.name}</CardTitle>
            {isSolved && (
              <Badge className="bg-green-500/20 text-green-400 border-green-500/30">
                Solved
              </Badge>
            )}
          </div>
          <div className="flex gap-2 mt-2">
            <Badge className={categoryColors[challenge.category] || categoryColors.misc}>
              {challenge.category}
            </Badge>
            <Badge className={difficultyColors[challenge.difficulty] || difficultyColors.easy}>
              {challenge.difficulty}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="p-4">
          <p className="text-sm text-gray-400 mb-4 line-clamp-2">{challenge.description}</p>
          <div className="flex justify-between items-center">
            <div className="flex items-center gap-4 text-sm text-gray-500">
              <div className="flex items-center gap-1">
                <Flag className="w-4 h-4" />
                <span>{challenge.points} pts</span>
              </div>
              {challenge.dollar_value > 0 && (
                <div className="flex items-center gap-1 text-green-400">
                  <span className="font-bold">${challenge.dollar_value}</span>
                </div>
              )}
              <div className="flex items-center gap-1">
                <Users className="w-4 h-4" />
                <span>{challenge.solves || 0} solves</span>
              </div>
            </div>
            <Button variant="ghost" size="sm" className="text-green-400 hover:text-green-300 hover:bg-green-500/10">
              View
            </Button>
          </div>
        </CardContent>
      </Card>
    </motion.div>
  );
}
