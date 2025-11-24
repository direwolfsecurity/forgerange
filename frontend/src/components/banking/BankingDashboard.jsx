import React, { useState, useEffect } from 'react';
//import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { DollarSign, TrendingUp, TrendingDown, Send, History, Wallet } from "lucide-react";
import { motion } from "framer-motion";
import TransferMoneyDialog from "./TransferMoneyDialog";
import TransactionHistory from "./TransactionHistory";

export default function BankingDashboard({ team }) {
  const [showTransferDialog, setShowTransferDialog] = useState(false);
  const queryClient = useQueryClient();

  const { data: bankAccount, isLoading } = useQuery({
    queryKey: ['bank-account', team?.id],
    queryFn: async () => {
      if (!team?.id) return null;
      const accounts = await base44.entities.BankAccount.filter({ team_id: team.id });
      return accounts[0] || null;
    },
    enabled: !!team?.id
  });

  const { data: transactions = [] } = useQuery({
    queryKey: ['transactions', team?.id],
    queryFn: async () => {
      if (!team?.id) return [];
      const sent = await base44.entities.Transaction.filter({ from_team_id: team.id });
      const received = await base44.entities.Transaction.filter({ to_team_id: team.id });
      return [...sent, ...received].sort((a, b) => 
        new Date(b.created_date) - new Date(a.created_date)
      );
    },
    enabled: !!team?.id
  });

  if (!team) {
    return (
      <Card className="bg-gray-900/50 border-yellow-500/20">
        <CardContent className="p-8 text-center">
          <Wallet className="w-12 h-12 mx-auto mb-4 text-yellow-500 opacity-50" />
          <p className="text-gray-400">You need to join a team to access banking features</p>
        </CardContent>
      </Card>
    );
  }

  if (isLoading) {
    return (
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardContent className="p-8 text-center">
          <p className="text-gray-400">Loading account...</p>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {/* Account Balance Card */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
      >
        <Card className="bg-gradient-to-br from-green-900/20 to-cyan-900/20 border-green-500/30 relative overflow-hidden">
          <div className="absolute top-0 right-0 w-64 h-64 bg-green-500/5 blur-3xl"></div>
          <CardHeader className="relative z-10">
            <div className="flex justify-between items-start">
              <div>
                <CardTitle className="text-gray-400 text-sm font-normal mb-2">
                  Account Balance
                </CardTitle>
                <div className="flex items-baseline gap-2">
                  <span className="text-5xl font-bold text-green-400">
                    ${bankAccount?.balance?.toLocaleString() || '0'}
                  </span>
                  <span className="text-gray-500">.00</span>
                </div>
              </div>
              <div className="p-3 bg-green-500/10 rounded-xl border border-green-500/20">
                <DollarSign className="w-8 h-8 text-green-400" />
              </div>
            </div>
          </CardHeader>
          <CardContent className="relative z-10">
            <div className="grid grid-cols-3 gap-4 mb-6">
              <div>
                <p className="text-xs text-gray-500 mb-1">Total Earned</p>
                <p className="text-lg font-bold text-green-400">
                  ${bankAccount?.total_earned?.toLocaleString() || '0'}
                </p>
              </div>
              <div>
                <p className="text-xs text-gray-500 mb-1">Total Received</p>
                <p className="text-lg font-bold text-cyan-400">
                  ${bankAccount?.total_received?.toLocaleString() || '0'}
                </p>
              </div>
              <div>
                <p className="text-xs text-gray-500 mb-1">Total Spent</p>
                <p className="text-lg font-bold text-red-400">
                  ${bankAccount?.total_spent?.toLocaleString() || '0'}
                </p>
              </div>
            </div>

            {bankAccount?.is_frozen ? (
              <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-lg mb-4">
                <p className="text-red-400 font-semibold">⚠️ Account Frozen</p>
                <p className="text-sm text-gray-400 mt-1">{bankAccount.frozen_reason || 'Contact administrator'}</p>
              </div>
            ) : (
              <Button
                onClick={() => setShowTransferDialog(true)}
                className="w-full bg-green-600 hover:bg-green-700"
              >
                <Send className="w-4 h-4 mr-2" />
                Send Money
              </Button>
            )}
          </CardContent>
        </Card>
      </motion.div>

      {/* Quick Stats */}
      <div className="grid md:grid-cols-2 gap-4">
        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-green-500/10 rounded-lg">
                <TrendingUp className="w-6 h-6 text-green-400" />
              </div>
              <div>
                <p className="text-xs text-gray-500">Recent Earnings</p>
                <p className="text-2xl font-bold text-green-400">
                  ${transactions
                    .filter(t => t.to_team_id === team.id && t.transaction_type === 'challenge_reward')
                    .slice(0, 5)
                    .reduce((sum, t) => sum + (t.amount || 0), 0)
                    .toLocaleString()}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-cyan-500/10 rounded-lg">
                <History className="w-6 h-6 text-cyan-400" />
              </div>
              <div>
                <p className="text-xs text-gray-500">Total Transactions</p>
                <p className="text-2xl font-bold text-cyan-400">
                  {transactions.length}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Transaction History */}
      <TransactionHistory transactions={transactions} currentTeamId={team.id} />

      {/* Transfer Dialog */}
      <TransferMoneyDialog
        isOpen={showTransferDialog}
        onClose={() => setShowTransferDialog(false)}
        fromTeam={team}
        currentBalance={bankAccount?.balance || 0}
      />
    </div>
  );
}
