import React from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ArrowUpRight, ArrowDownLeft, DollarSign, Trophy } from "lucide-react";
import { format } from "date-fns";
import { motion } from "framer-motion";

export default function TransactionHistory({ transactions, currentTeamId }) {
  const getTransactionIcon = (transaction) => {
    if (transaction.from_team_id === currentTeamId) {
      return <ArrowUpRight className="w-4 h-4 text-red-400" />;
    } else if (transaction.to_team_id === currentTeamId) {
      if (transaction.transaction_type === 'challenge_reward') {
        return <Trophy className="w-4 h-4 text-green-400" />;
      }
      return <ArrowDownLeft className="w-4 h-4 text-green-400" />;
    }
    return <DollarSign className="w-4 h-4 text-gray-400" />;
  };

  const getTransactionColor = (transaction) => {
    if (transaction.from_team_id === currentTeamId) {
      return 'text-red-400';
    } else if (transaction.to_team_id === currentTeamId) {
      return 'text-green-400';
    }
    return 'text-gray-400';
  };

  const getTransactionLabel = (transaction) => {
    const typeLabels = {
      challenge_reward: 'Challenge Reward',
      transfer: 'Transfer',
      admin_deposit: 'Admin Deposit',
      admin_withdrawal: 'Admin Withdrawal',
      starting_balance: 'Starting Balance',
      purchase: 'Purchase'
    };
    return typeLabels[transaction.transaction_type] || transaction.transaction_type;
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="text-green-400">Transaction History</CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        {transactions.length === 0 ? (
          <div className="text-center py-8">
            <DollarSign className="w-12 h-12 mx-auto mb-4 text-gray-600 opacity-50" />
            <p className="text-gray-500">No transactions yet</p>
          </div>
        ) : (
          <div className="space-y-3 max-h-96 overflow-y-auto">
            {transactions.map((transaction, index) => (
              <motion.div
                key={transaction.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.03 }}
                className="flex items-center justify-between p-4 bg-gray-800/50 rounded-lg border border-green-500/10 hover:border-green-500/20 transition-all"
              >
                <div className="flex items-center gap-4">
                  <div className="p-2 bg-gray-700/50 rounded-lg">
                    {getTransactionIcon(transaction)}
                  </div>
                  <div>
                    <p className="font-medium text-gray-200">
                      {transaction.description || getTransactionLabel(transaction)}
                    </p>
                    <div className="flex items-center gap-2 mt-1">
                      <p className="text-xs text-gray-500">
                        {transaction.created_date ? format(new Date(transaction.created_date), "MMM d, HH:mm") : ''}
                      </p>
                      <Badge variant="outline" className="text-xs">
                        {getTransactionLabel(transaction)}
                      </Badge>
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <p className={`text-lg font-bold ${getTransactionColor(transaction)}`}>
                    {transaction.from_team_id === currentTeamId ? '-' : '+'}
                    ${transaction.amount?.toLocaleString() || '0'}
                  </p>
                </div>
              </motion.div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}