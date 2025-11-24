import React from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Activity, CheckCircle } from "lucide-react";
import { motion } from "framer-motion";
import { format } from "date-fns";
import { Skeleton } from "@/components/ui/skeleton";

export default function RecentActivity({ submissions, isLoading }) {
  const recentSolves = submissions
    .filter(s => s.is_correct)
    .slice(0, 10);

  return (
    <Card className="bg-gray-900/50 border-green-500/20 backdrop-blur-sm">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="flex items-center gap-2 text-green-400">
          <Activity className="w-5 h-5" />
          Recent Solves
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        {isLoading ? (
          <div className="space-y-4">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="flex items-start gap-3">
                <Skeleton className="w-5 h-5 rounded-full bg-gray-800 mt-0.5" />
                <div className="flex-1">
                  <Skeleton className="h-4 w-40 bg-gray-800 mb-1" />
                  <Skeleton className="h-3 w-24 bg-gray-800" />
                </div>
              </div>
            ))}
          </div>
        ) : recentSolves.length === 0 ? (
          <p className="text-gray-500 text-center py-4">No solves yet</p>
        ) : (
          <div className="space-y-4 max-h-96 overflow-y-auto">
            {recentSolves.map((submission, index) => (
              <motion.div
                key={submission.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.05 }}
                className="flex items-start gap-3 p-2 rounded-lg hover:bg-green-500/5 transition-colors"
              >
                <CheckCircle className="w-5 h-5 text-green-400 mt-0.5 flex-shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-300">
                    <span className="font-medium text-green-400">Team solved a challenge</span>
                  </p>
                  <p className="text-xs text-gray-500 mt-1">
                    {submission.created_date ? format(new Date(submission.created_date), "MMM d, HH:mm") : ""}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-sm font-bold text-green-400">+{submission.points_earned}</p>
                </div>
              </motion.div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}