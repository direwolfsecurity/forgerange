import React, { useState, useEffect, useRef } from 'react';
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Send, DollarSign, Users, AlertCircle, Flag } from "lucide-react";
import { format } from "date-fns";
import { motion, AnimatePresence } from "framer-motion";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";

export default function ChatWindow({ team }) {
  const [message, setMessage] = useState('');
  const [selectedRecipient, setSelectedRecipient] = useState('public');
  const [showPaymentDialog, setShowPaymentDialog] = useState(false);
  const [paymentAmount, setPaymentAmount] = useState('');
  const [paymentDescription, setPaymentDescription] = useState('');
  const messagesEndRef = useRef(null);
  const queryClient = useQueryClient();

  const { data: teams = [] } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list(),
  });

  const { data: messages = [], refetch: refetchMessages } = useQuery({
    queryKey: ['chat-messages', team?.id],
    queryFn: async () => {
      if (!team?.id) return [];
      
      // Get messages where team is sender or recipient
      const sent = await base44.entities.ChatMessage.filter({ from_team_id: team.id });
      const received = await base44.entities.ChatMessage.filter({ to_team_id: team.id });
      const publicMessages = await base44.entities.ChatMessage.filter({ to_team_id: null });
      
      const allMessages = [...sent, ...received, ...publicMessages];
      const uniqueMessages = Array.from(
        new Map(allMessages.map(m => [m.id, m])).values()
      );
      
      return uniqueMessages.sort((a, b) => 
        new Date(a.created_date) - new Date(b.created_date)
      );
    },
    enabled: !!team?.id,
    refetchInterval: 3000, // Poll every 3 seconds for new messages
  });

  const { data: bankAccount } = useQuery({
    queryKey: ['bank-account', team?.id],
    queryFn: async () => {
      if (!team?.id) return null;
      const accounts = await base44.entities.BankAccount.filter({ team_id: team.id });
      return accounts[0] || null;
    },
    enabled: !!team?.id
  });

  const sendMessageMutation = useMutation({
    mutationFn: async ({ message, toTeamId, messageType = 'text' }) => {
      const newMessage = await base44.entities.ChatMessage.create({
        from_team_id: team.id,
        to_team_id: toTeamId === 'public' ? null : toTeamId,
        message: message,
        message_type: messageType,
        is_read: false,
        metadata: {
          from_team_name: team.name
        }
      });
      return newMessage;
    },
    onSuccess: () => {
      setMessage('');
      queryClient.invalidateQueries(['chat-messages']);
      refetchMessages();
    },
  });

  const sendPaymentRequestMutation = useMutation({
    mutationFn: async ({ toTeamId, amount, description }) => {
      const newMessage = await base44.entities.ChatMessage.create({
        from_team_id: team.id,
        to_team_id: toTeamId,
        message: `Payment request: $${amount} - ${description}`,
        message_type: 'payment_request',
        is_read: false,
        metadata: {
          from_team_name: team.name,
          amount: parseFloat(amount),
          description: description
        }
      });
      return newMessage;
    },
    onSuccess: () => {
      setShowPaymentDialog(false);
      setPaymentAmount('');
      setPaymentDescription('');
      queryClient.invalidateQueries(['chat-messages']);
      refetchMessages();
    },
  });

  const markAsReadMutation = useMutation({
    mutationFn: async (messageId) => {
      await base44.entities.ChatMessage.update(messageId, { is_read: true });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['chat-messages']);
    },
  });

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    // Mark unread messages as read
    messages
      .filter(m => m.to_team_id === team?.id && !m.is_read)
      .forEach(m => markAsReadMutation.mutate(m.id));
  }, [messages, team?.id]);

  const handleSendMessage = (e) => {
    e.preventDefault();
    if (!message.trim() || !team) return;

    sendMessageMutation.mutate({
      message: message.trim(),
      toTeamId: selectedRecipient,
      messageType: 'text'
    });
  };

  const handleSendPaymentRequest = () => {
    if (!paymentAmount || !paymentDescription || selectedRecipient === 'public') return;

    sendPaymentRequestMutation.mutate({
      toTeamId: selectedRecipient,
      amount: paymentAmount,
      description: paymentDescription
    });
  };

  const getMessageBgColor = (msg) => {
    if (msg.message_type === 'system') return 'bg-purple-500/10 border-purple-500/30';
    if (msg.message_type === 'payment_request') return 'bg-yellow-500/10 border-yellow-500/30';
    if (msg.message_type === 'payment_sent') return 'bg-green-500/10 border-green-500/30';
    if (msg.from_team_id === team?.id) return 'bg-cyan-500/10 border-cyan-500/30';
    return 'bg-gray-800/50 border-green-500/10';
  };

  const filteredMessages = selectedRecipient === 'public'
    ? messages.filter(m => !m.to_team_id)
    : messages.filter(m => 
        (m.from_team_id === team?.id && m.to_team_id === selectedRecipient) ||
        (m.to_team_id === team?.id && m.from_team_id === selectedRecipient)
      );

  if (!team) {
    return (
      <Card className="bg-gray-900/50 border-yellow-500/20">
        <CardContent className="p-8 text-center">
          <Users className="w-12 h-12 mx-auto mb-4 text-yellow-500 opacity-50" />
          <p className="text-gray-400">You need to join a team to access chat</p>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      {/* Chat Header */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader className="border-b border-green-500/10">
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400 flex items-center gap-2">
              <Users className="w-5 h-5" />
              Team Chat
            </CardTitle>
            <div className="flex gap-3">
              <Select value={selectedRecipient} onValueChange={setSelectedRecipient}>
                <SelectTrigger className="w-48 bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20">
                  <SelectItem value="public" className="text-gray-200">
                    📢 Public Channel
                  </SelectItem>
                  {teams.filter(t => t.id !== team.id).map(t => (
                    <SelectItem key={t.id} value={t.id} className="text-gray-200">
                      💬 {t.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {selectedRecipient !== 'public' && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowPaymentDialog(true)}
                  className="border-green-500/30 text-green-400 hover:bg-green-500/10"
                >
                  <DollarSign className="w-4 h-4 mr-2" />
                  Request Payment
                </Button>
              )}
            </div>
          </div>
        </CardHeader>

        {/* Messages Area */}
        <CardContent className="p-4">
          <div className="h-96 overflow-y-auto mb-4 space-y-3 pr-2">
            <AnimatePresence>
              {filteredMessages.map((msg, index) => (
                <motion.div
                  key={msg.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.02 }}
                  className={`p-3 rounded-lg border ${getMessageBgColor(msg)}`}
                >
                  <div className="flex justify-between items-start mb-2">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-gray-200">
                        {msg.from_team_id === team.id 
                          ? 'You' 
                          : teams.find(t => t.id === msg.from_team_id)?.name || 'System'}
                      </span>
                      {msg.message_type !== 'text' && (
                        <Badge variant="outline" className="text-xs">
                          {msg.message_type.replace('_', ' ')}
                        </Badge>
                      )}
                    </div>
                    <span className="text-xs text-gray-500">
                      {msg.created_date ? format(new Date(msg.created_date), 'HH:mm') : ''}
                    </span>
                  </div>
                  <p className="text-gray-300 text-sm">{msg.message}</p>
                  
                  {msg.message_type === 'payment_request' && msg.to_team_id === team.id && (
                    <div className="mt-3 flex gap-2">
                      <Button
                        size="sm"
                        className="bg-green-600 hover:bg-green-700"
                        onClick={() => {
                          // This would integrate with the transfer system
                          console.log('Pay request:', msg.metadata);
                        }}
                      >
                        Pay ${msg.metadata?.amount}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        className="border-gray-600"
                      >
                        Decline
                      </Button>
                    </div>
                  )}
                </motion.div>
              ))}
            </AnimatePresence>
            <div ref={messagesEndRef} />
            
            {filteredMessages.length === 0 && (
              <div className="text-center py-12">
                <Users className="w-12 h-12 mx-auto mb-4 text-gray-600 opacity-50" />
                <p className="text-gray-500">
                  {selectedRecipient === 'public' 
                    ? 'No public messages yet. Start the conversation!' 
                    : 'No messages yet. Say hello!'}
                </p>
              </div>
            )}
          </div>

          {/* Message Input */}
          <form onSubmit={handleSendMessage} className="flex gap-2">
            <Input
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={`Message ${selectedRecipient === 'public' ? 'everyone' : 'team'}...`}
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
            <Button 
              type="submit" 
              className="bg-green-600 hover:bg-green-700"
              disabled={!message.trim() || sendMessageMutation.isPending}
            >
              <Send className="w-4 h-4" />
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Payment Request Dialog */}
      <Dialog open={showPaymentDialog} onOpenChange={setShowPaymentDialog}>
        <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200">
          <DialogHeader>
            <DialogTitle className="text-green-400 flex items-center gap-2">
              <DollarSign className="w-5 h-5" />
              Request Payment
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-4">
            <div>
              <Label htmlFor="payment_amount" className="text-gray-300">Amount *</Label>
              <Input
                id="payment_amount"
                type="number"
                step="0.01"
                min="0.01"
                value={paymentAmount}
                onChange={(e) => setPaymentAmount(e.target.value)}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="0.00"
              />
            </div>

            <div>
              <Label htmlFor="payment_desc" className="text-gray-300">What is this for? *</Label>
              <Textarea
                id="payment_desc"
                value={paymentDescription}
                onChange={(e) => setPaymentDescription(e.target.value)}
                className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                placeholder="E.g., 'Intel on Challenge 5', 'Network diagram', etc."
              />
            </div>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowPaymentDialog(false)}
              className="border-gray-600"
            >
              Cancel
            </Button>
            <Button
              onClick={handleSendPaymentRequest}
              className="bg-green-600 hover:bg-green-700"
              disabled={!paymentAmount || !paymentDescription || sendPaymentRequestMutation.isPending}
            >
              Send Request
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
