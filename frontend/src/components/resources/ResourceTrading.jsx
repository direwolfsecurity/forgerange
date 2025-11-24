import React, { useState } from 'react';
//import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ShoppingCart, Send, TrendingUp, History, Users } from "lucide-react";
import { useToast } from "@/components/ui/use-toast";
import { motion } from "framer-motion";
import { format } from "date-fns";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";

export default function ResourceTrading({ team }) {
  const [showOfferDialog, setShowOfferDialog] = useState(false);
  const [selectedResource, setSelectedResource] = useState('');
  const [offerAmount, setOfferAmount] = useState('');
  const [askingPrice, setAskingPrice] = useState('');
  const [recipientTeam, setRecipientTeam] = useState('');

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const { data: resourceTypes = [] } = useQuery({
    queryKey: ['resource-types'],
    queryFn: () => base44.entities.ResourceType.list(),
  });

  const { data: inventory = [] } = useQuery({
    queryKey: ['team-inventory', team?.id],
    queryFn: async () => {
      if (!team?.id) return [];
      return await base44.entities.TeamResourceInventory.filter({ team_id: team.id });
    },
    enabled: !!team?.id,
  });

  const { data: teams = [] } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list(),
  });

  const { data: tradeHistory = [] } = useQuery({
    queryKey: ['trade-history', team?.id],
    queryFn: async () => {
      if (!team?.id) return [];
      const trades = await base44.entities.ResourceTransaction.filter({
        transaction_type: 'trade'
      });
      return trades
        .filter(t => t.from_team_id === team.id || t.to_team_id === team.id)
        .sort((a, b) => new Date(b.created_date) - new Date(a.created_date))
        .slice(0, 20);
    },
    enabled: !!team?.id,
    refetchInterval: 10000,
  });

  const createTradeMutation = useMutation({
    mutationFn: async ({ resourceTypeId, amount, dollarValue, toTeamId }) => {
      // Create the resource transaction
      const transaction = await base44.entities.ResourceTransaction.create({
        from_team_id: team.id,
        to_team_id: toTeamId,
        resource_type_id: resourceTypeId,
        amount: parseFloat(amount),
        transaction_type: 'trade',
        dollar_value: parseFloat(dollarValue),
        metadata: {
          from_team_name: team.name,
          to_team_name: teams.find(t => t.id === toTeamId)?.name
        }
      });

      // Update sender's inventory
      const senderInv = inventory.find(inv => inv.resource_type_id === resourceTypeId);
      if (senderInv) {
        await base44.entities.TeamResourceInventory.update(senderInv.id, {
          current_amount: senderInv.current_amount - parseFloat(amount),
          total_traded_away: (senderInv.total_traded_away || 0) + parseFloat(amount)
        });
      }

      // Update or create receiver's inventory
      const receiverInvs = await base44.entities.TeamResourceInventory.filter({
        team_id: toTeamId,
        resource_type_id: resourceTypeId
      });

      if (receiverInvs.length > 0) {
        const receiverInv = receiverInvs[0];
        await base44.entities.TeamResourceInventory.update(receiverInv.id, {
          current_amount: receiverInv.current_amount + parseFloat(amount),
          total_traded_received: (receiverInv.total_traded_received || 0) + parseFloat(amount)
        });
      } else {
        await base44.entities.TeamResourceInventory.create({
          team_id: toTeamId,
          resource_type_id: resourceTypeId,
          current_amount: parseFloat(amount),
          total_traded_received: parseFloat(amount),
          generation_rate_per_hour: 0,
          consumption_rate_per_hour: 0
        });
      }

      // Handle dollar transaction if there's a price
      if (parseFloat(dollarValue) > 0) {
        const senderAccount = await base44.entities.BankAccount.filter({ team_id: team.id });
        const receiverAccount = await base44.entities.BankAccount.filter({ team_id: toTeamId });

        if (receiverAccount.length > 0) {
          await base44.entities.BankAccount.update(receiverAccount[0].id, {
            balance: receiverAccount[0].balance - parseFloat(dollarValue),
            total_spent: (receiverAccount[0].total_spent || 0) + parseFloat(dollarValue)
          });
        }

        if (senderAccount.length > 0) {
          await base44.entities.BankAccount.update(senderAccount[0].id, {
            balance: senderAccount[0].balance + parseFloat(dollarValue),
            total_received: (senderAccount[0].total_received || 0) + parseFloat(dollarValue)
          });
        }

        // Create dollar transaction
        await base44.entities.Transaction.create({
          from_team_id: toTeamId,
          to_team_id: team.id,
          amount: parseFloat(dollarValue),
          transaction_type: 'purchase',
          reference_id: transaction.id,
          description: `Purchase of ${amount} ${resourceTypes.find(rt => rt.id === resourceTypeId)?.name}`,
          metadata: {
            resource_type_id: resourceTypeId,
            resource_amount: parseFloat(amount)
          }
        });
      }

      return transaction;
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['team-inventory']);
      queryClient.invalidateQueries(['trade-history']);
      queryClient.invalidateQueries(['bank-account']);
      setShowOfferDialog(false);
      setSelectedResource('');
      setOfferAmount('');
      setAskingPrice('');
      setRecipientTeam('');
      toast({
        title: "Trade Completed",
        description: "Resources have been transferred successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Trade Failed",
        description: error.message || "Unable to complete trade.",
        variant: "destructive",
      });
    }
  });

  const handleCreateTrade = () => {
    if (!selectedResource || !offerAmount || !recipientTeam) {
      toast({
        title: "Missing Information",
        description: "Please fill in all required fields.",
        variant: "destructive",
      });
      return;
    }

    const inv = inventory.find(i => i.resource_type_id === selectedResource);
    if (!inv || inv.current_amount < parseFloat(offerAmount)) {
      toast({
        title: "Insufficient Resources",
        description: "You don't have enough of this resource to trade.",
        variant: "destructive",
      });
      return;
    }

    createTradeMutation.mutate({
      resourceTypeId: selectedResource,
      amount: offerAmount,
      dollarValue: askingPrice || 0,
      toTeamId: recipientTeam
    });
  };

  const getResourceType = (id) => resourceTypes.find(rt => rt.id === id);
  const getTeamName = (id) => teams.find(t => t.id === id)?.name || 'Unknown';

  const tradeableResources = resourceTypes.filter(rt => rt.is_tradeable);

  return (
    <div className="space-y-6">
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400 flex items-center gap-2">
              <ShoppingCart className="w-5 h-5" />
              Resource Trading
            </CardTitle>
            <Button
              onClick={() => setShowOfferDialog(true)}
              className="bg-green-600 hover:bg-green-700"
              disabled={tradeableResources.length === 0}
            >
              <Send className="w-4 h-4 mr-2" />
              Create Trade
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          <p className="text-gray-400 text-sm">
            Trade resources with other teams. Set your price or offer resources for free.
          </p>
        </CardContent>
      </Card>

      {/* Trade History */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <CardTitle className="text-green-400 flex items-center gap-2">
            <History className="w-5 h-5" />
            Recent Trades
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {tradeHistory.map((trade, index) => {
              const rt = getResourceType(trade.resource_type_id);
              const isSender = trade.from_team_id === team.id;

              return (
                <motion.div
                  key={trade.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                  className="flex items-center justify-between p-4 bg-gray-800/50 rounded-lg border border-green-500/10"
                >
                  <div className="flex items-center gap-4">
                    <div className={`p-2 rounded-lg ${isSender ? 'bg-red-500/10' : 'bg-green-500/10'}`}>
                      {isSender ? (
                        <TrendingUp className="w-5 h-5 text-red-400 rotate-180" />
                      ) : (
                        <TrendingUp className="w-5 h-5 text-green-400" />
                      )}
                    </div>
                    <div>
                      <p className="font-semibold text-gray-200">
                        {isSender ? 'Sent' : 'Received'} {trade.amount} {rt?.unit} {rt?.icon} {rt?.name}
                      </p>
                      <p className="text-sm text-gray-500">
                        {isSender ? 'To' : 'From'}: {getTeamName(isSender ? trade.to_team_id : trade.from_team_id)}
                      </p>
                    </div>
                  </div>
                  <div className="text-right">
                    {trade.dollar_value > 0 && (
                      <p className="font-semibold text-cyan-400">
                        {isSender ? '+' : '-'}${trade.dollar_value}
                      </p>
                    )}
                    <p className="text-xs text-gray-500">
                      {format(new Date(trade.created_date), 'MMM d, HH:mm')}
                    </p>
                  </div>
                </motion.div>
              );
            })}

            {tradeHistory.length === 0 && (
              <p className="text-center text-gray-500 py-8">No trade history yet</p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Create Trade Dialog */}
      <Dialog open={showOfferDialog} onOpenChange={setShowOfferDialog}>
        <DialogContent className="bg-gray-900 border-green-500/20">
          <DialogHeader>
            <DialogTitle className="text-green-400">Create Resource Trade</DialogTitle>
          </DialogHeader>

          <div className="space-y-4 py-4">
            <div>
              <Label htmlFor="resource" className="text-gray-300">Resource Type *</Label>
              <Select value={selectedResource} onValueChange={setSelectedResource}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue placeholder="Select resource" />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20">
                  {tradeableResources.map(rt => {
                    const inv = inventory.find(i => i.resource_type_id === rt.id);
                    return (
                      <SelectItem key={rt.id} value={rt.id} className="text-gray-200">
                        {rt.icon} {rt.name} (Available: {inv?.current_amount.toFixed(1) || 0} {rt.unit})
                      </SelectItem>
                    );
                  })}
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="amount" className="text-gray-300">Amount *</Label>
              <Input
                id="amount"
                type="number"
                step="0.1"
                value={offerAmount}
                onChange={(e) => setOfferAmount(e.target.value)}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="10.0"
              />
            </div>

            <div>
              <Label htmlFor="recipient" className="text-gray-300">Recipient Team *</Label>
              <Select value={recipientTeam} onValueChange={setRecipientTeam}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue placeholder="Select team" />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20">
                  {teams.filter(t => t.id !== team.id).map(t => (
                    <SelectItem key={t.id} value={t.id} className="text-gray-200">
                      {t.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="price" className="text-gray-300">Asking Price (Optional)</Label>
              <Input
                id="price"
                type="number"
                step="0.01"
                value={askingPrice}
                onChange={(e) => setAskingPrice(e.target.value)}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="0.00"
              />
              <p className="text-xs text-gray-500 mt-1">
                Leave empty for a free transfer
              </p>
            </div>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowOfferDialog(false)}
              className="border-gray-600"
            >
              Cancel
            </Button>
            <Button
              onClick={handleCreateTrade}
              className="bg-green-600 hover:bg-green-700"
              disabled={createTradeMutation.isPending}
            >
              {createTradeMutation.isPending ? 'Processing...' : 'Complete Trade'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
