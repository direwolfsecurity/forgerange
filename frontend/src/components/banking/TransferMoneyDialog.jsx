import React, { useState } from 'react';
//import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Send, AlertCircle, CheckCircle } from "lucide-react";

export default function TransferMoneyDialog({ isOpen, onClose, fromTeam, currentBalance }) {
  const [toTeamId, setToTeamId] = useState('');
  const [amount, setAmount] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  const queryClient = useQueryClient();

  const { data: teams = [] } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list(),
  });

  const transferMutation = useMutation({
    mutationFn: async ({ toTeamId, amount, description }) => {
      const parsedAmount = parseFloat(amount);
      
      if (parsedAmount <= 0) {
        throw new Error('Amount must be greater than zero');
      }
      
      if (parsedAmount > currentBalance) {
        throw new Error('Insufficient funds');
      }

      // Get both bank accounts
      const [fromAccounts, toAccounts] = await Promise.all([
        base44.entities.BankAccount.filter({ team_id: fromTeam.id }),
        base44.entities.BankAccount.filter({ team_id: toTeamId })
      ]);

      const fromAccount = fromAccounts[0];
      const toAccount = toAccounts[0];

      if (!fromAccount || !toAccount) {
        throw new Error('Bank account not found');
      }

      if (fromAccount.is_frozen) {
        throw new Error('Your account is frozen');
      }

      // Create transaction record
      const transaction = await base44.entities.Transaction.create({
        from_team_id: fromTeam.id,
        to_team_id: toTeamId,
        amount: parsedAmount,
        transaction_type: 'transfer',
        description: description || `Transfer from ${fromTeam.name}`,
        status: 'completed',
        metadata: {
          from_team_name: fromTeam.name,
          to_team_name: teams.find(t => t.id === toTeamId)?.name
        }
      });

      // Update from account
      await base44.entities.BankAccount.update(fromAccount.id, {
        balance: fromAccount.balance - parsedAmount,
        total_spent: (fromAccount.total_spent || 0) + parsedAmount
      });

      // Update to account
      await base44.entities.BankAccount.update(toAccount.id, {
        balance: toAccount.balance + parsedAmount,
        total_received: (toAccount.total_received || 0) + parsedAmount
      });

      return transaction;
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['bank-account']);
      queryClient.invalidateQueries(['transactions']);
      setSuccess(true);
      setTimeout(() => {
        setSuccess(false);
        onClose();
        setToTeamId('');
        setAmount('');
        setDescription('');
      }, 2000);
    },
    onError: (error) => {
      setError(error.message || 'Transfer failed');
    }
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');
    
    if (!toTeamId) {
      setError('Please select a recipient team');
      return;
    }
    
    if (toTeamId === fromTeam.id) {
      setError('Cannot transfer to your own team');
      return;
    }

    transferMutation.mutate({ toTeamId, amount, description });
  };

  const availableTeams = teams.filter(t => t.id !== fromTeam?.id);

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200">
        <DialogHeader>
          <DialogTitle className="text-green-400 flex items-center gap-2">
            <Send className="w-5 h-5" />
            Send Money
          </DialogTitle>
        </DialogHeader>

        {success ? (
          <div className="py-8 text-center">
            <CheckCircle className="w-16 h-16 mx-auto mb-4 text-green-400" />
            <p className="text-xl font-bold text-green-400">Transfer Successful!</p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="p-4 bg-cyan-500/10 rounded-lg border border-cyan-500/20">
              <p className="text-sm text-cyan-400">Available Balance</p>
              <p className="text-2xl font-bold text-cyan-400">
                ${currentBalance?.toLocaleString() || '0'}
              </p>
            </div>

            <div>
              <Label htmlFor="to_team" className="text-gray-300">Recipient Team *</Label>
              <Select value={toTeamId} onValueChange={setToTeamId}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue placeholder="Select a team" />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20">
                  {availableTeams.map(team => (
                    <SelectItem key={team.id} value={team.id} className="text-gray-200">
                      {team.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="amount" className="text-gray-300">Amount *</Label>
              <Input
                id="amount"
                type="number"
                step="0.01"
                min="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="0.00"
                required
              />
            </div>

            <div>
              <Label htmlFor="description" className="text-gray-300">Description (Optional)</Label>
              <Textarea
                id="description"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                placeholder="What is this payment for?"
              />
            </div>

            {error && (
              <Alert className="bg-red-500/10 border-red-500/30">
                <AlertCircle className="h-4 w-4 text-red-400" />
                <AlertDescription className="text-red-400">
                  {error}
                </AlertDescription>
              </Alert>
            )}

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                className="border-gray-600"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-green-600 hover:bg-green-700"
                disabled={transferMutation.isPending}
              >
                {transferMutation.isPending ? 'Processing...' : 'Send Money'}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
