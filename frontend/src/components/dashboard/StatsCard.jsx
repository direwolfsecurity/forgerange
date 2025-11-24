import React from 'react';
import { Card } from "@/components/ui/card";
import { motion } from "framer-motion";

export default function StatsCard({ title, value, icon: Icon, gradient, delay = 0 }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay }}
    >
      <Card className="relative overflow-hidden bg-gray-900/50 border-green-500/20 backdrop-blur-sm hover:border-green-500/40 transition-all duration-300">
        <div className={`absolute top-0 right-0 w-32 h-32 ${gradient} opacity-10 blur-3xl`}></div>
        <div className="p-6 relative z-10">
          <div className="flex justify-between items-start">
            <div>
              <p className="text-sm font-medium text-gray-400 mb-2">{title}</p>
              <p className="text-3xl font-bold text-green-400">{value}</p>
            </div>
            <div className="p-3 rounded-xl bg-green-500/10 border border-green-500/20">
              <Icon className="w-6 h-6 text-green-400" />
            </div>
          </div>
        </div>
      </Card>
    </motion.div>
  );
}