import React, { useState } from 'react';
//import { base44 } from "@/api/base44Client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Plus, Trash2, Edit, Save, X, Link as LinkIcon, ArrowRight, Clock, Trophy } from "lucide-react";
import { motion } from "framer-motion";
import { useToast } from "@/components/ui/use-toast";

export default function PuzzleChainManager({ chains, challenges, targets }) {
  const [showForm, setShowForm] = useState(false);
  const [editingChain, setEditingChain] = useState(null);
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    category: 'mixed',
    difficulty: 'medium',
    chain_items: [],
    total_points: 0,
    bonus_points: 0,
    total_dollar_value: 0,
    time_limit_minutes: 0,
    is_active: true,
    requires_sequential: true,
    event_id: '',
    icon: '🔗',
    completion_message: ''
  });

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const createChainMutation = useMutation({
    mutationFn: (data) => base44.entities.PuzzleChain.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['puzzle-chains']);
      resetForm();
      toast({ title: "Puzzle Chain Created", description: "New chain has been added." });
    },
  });

  const updateChainMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.PuzzleChain.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['puzzle-chains']);
      resetForm();
      toast({ title: "Puzzle Chain Updated", description: "Chain has been updated." });
    },
  });

  const deleteChainMutation = useMutation({
    mutationFn: (id) => base44.entities.PuzzleChain.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['puzzle-chains']);
      toast({ title: "Puzzle Chain Deleted", description: "Chain has been removed." });
    },
  });

  const resetForm = () => {
    setFormData({
      name: '',
      description: '',
      category: 'mixed',
      difficulty: 'medium',
      chain_items: [],
      total_points: 0,
      bonus_points: 0,
      total_dollar_value: 0,
      time_limit_minutes: 0,
      is_active: true,
      requires_sequential: true,
      event_id: '',
      icon: '🔗',
      completion_message: ''
    });
    setEditingChain(null);
    setShowForm(false);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    
    if (editingChain) {
      updateChainMutation.mutate({ id: editingChain.id, data: formData });
    } else {
      createChainMutation.mutate(formData);
    }
  };

  const handleEdit = (chain) => {
    setEditingChain(chain);
    setFormData({
      name: chain.name,
      description: chain.description,
      category: chain.category,
      difficulty: chain.difficulty,
      chain_items: chain.chain_items || [],
      total_points: chain.total_points || 0,
      bonus_points: chain.bonus_points || 0,
      total_dollar_value: chain.total_dollar_value || 0,
      time_limit_minutes: chain.time_limit_minutes || 0,
      is_active: chain.is_active !== false,
      requires_sequential: chain.requires_sequential !== false,
      event_id: chain.event_id || '',
      icon: chain.icon || '🔗',
      completion_message: chain.completion_message || ''
    });
    setShowForm(true);
  };

  const addChainItem = () => {
    setFormData({
      ...formData,
      chain_items: [
        ...formData.chain_items,
        {
          order: formData.chain_items.length,
          item_type: 'challenge',
          item_id: '',
          unlock_hint: '',
          time_limit_minutes: 0
        }
      ]
    });
  };

  const removeChainItem = (index) => {
    const newItems = formData.chain_items.filter((_, i) => i !== index);
    setFormData({ ...formData, chain_items: newItems });
  };

  const updateChainItem = (index, field, value) => {
    const newItems = [...formData.chain_items];
    newItems[index] = { ...newItems[index], [field]: value };
    setFormData({ ...formData, chain_items: newItems });
  };

  const getItemName = (item) => {
    if (item.item_type === 'challenge') {
      const challenge = challenges.find(c => c.id === item.item_id);
      return challenge ? challenge.name : 'Unknown Challenge';
    } else {
      const target = targets.find(t => t.id === item.item_id);
      return target ? target.name : 'Unknown Target';
    }
  };

  const difficultyColors = {
    easy: "bg-green-500/20 text-green-400",
    medium: "bg-yellow-500/20 text-yellow-400",
    hard: "bg-orange-500/20 text-orange-400",
    insane: "bg-red-500/20 text-red-400"
  };

  return (
    <div className="space-y-6">
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400">Puzzle Chain Management</CardTitle>
            <Button
              onClick={() => { setShowForm(!showForm); setEditingChain(null); }}
              className="bg-green-600 hover:bg-green-700"
            >
              <Plus className="w-4 h-4 mr-2" />
              Create Chain
            </Button>
          </div>
        </CardHeader>
        {showForm && (
          <CardContent className="border-t border-green-500/10">
            <form onSubmit={handleSubmit} className="space-y-4 mt-6">
              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="name" className="text-gray-300">Chain Name *</Label>
                  <Input
                    id="name"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="icon" className="text-gray-300">Icon/Emoji</Label>
                  <Input
                    id="icon"
                    value={formData.icon}
                    onChange={(e) => setFormData({ ...formData, icon: e.target.value })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="🔗"
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="description" className="text-gray-300">Description</Label>
                <Textarea
                  id="description"
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                />
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="category" className="text-gray-300">Category</Label>
                  <Select value={formData.category} onValueChange={(v) => setFormData({ ...formData, category: v })}>
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectItem value="web" className="text-gray-200">Web</SelectItem>
                      <SelectItem value="crypto" className="text-gray-200">Crypto</SelectItem>
                      <SelectItem value="forensics" className="text-gray-200">Forensics</SelectItem>
                      <SelectItem value="pwn" className="text-gray-200">Pwn</SelectItem>
                      <SelectItem value="reverse" className="text-gray-200">Reverse</SelectItem>
                      <SelectItem value="network" className="text-gray-200">Network</SelectItem>
                      <SelectItem value="mixed" className="text-gray-200">Mixed</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div>
                  <Label htmlFor="difficulty" className="text-gray-300">Difficulty</Label>
                  <Select value={formData.difficulty} onValueChange={(v) => setFormData({ ...formData, difficulty: v })}>
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectItem value="easy" className="text-gray-200">Easy</SelectItem>
                      <SelectItem value="medium" className="text-gray-200">Medium</SelectItem>
                      <SelectItem value="hard" className="text-gray-200">Hard</SelectItem>
                      <SelectItem value="insane" className="text-gray-200">Insane</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="grid md:grid-cols-4 gap-4">
                <div>
                  <Label htmlFor="total_points" className="text-gray-300">Total Points</Label>
                  <Input
                    id="total_points"
                    type="number"
                    value={formData.total_points}
                    onChange={(e) => setFormData({ ...formData, total_points: parseInt(e.target.value) || 0 })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>

                <div>
                  <Label htmlFor="bonus_points" className="text-gray-300">Bonus Points</Label>
                  <Input
                    id="bonus_points"
                    type="number"
                    value={formData.bonus_points}
                    onChange={(e) => setFormData({ ...formData, bonus_points: parseInt(e.target.value) || 0 })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>

                <div>
                  <Label htmlFor="total_dollar_value" className="text-gray-300">Dollar Value</Label>
                  <Input
                    id="total_dollar_value"
                    type="number"
                    value={formData.total_dollar_value}
                    onChange={(e) => setFormData({ ...formData, total_dollar_value: parseInt(e.target.value) || 0 })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>

                <div>
                  <Label htmlFor="time_limit" className="text-gray-300">Time Limit (min)</Label>
                  <Input
                    id="time_limit"
                    type="number"
                    value={formData.time_limit_minutes}
                    onChange={(e) => setFormData({ ...formData, time_limit_minutes: parseInt(e.target.value) || 0 })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>
              </div>

              <div className="flex items-center gap-4">
                <label className="flex items-center gap-2 text-gray-300">
                  <input
                    type="checkbox"
                    checked={formData.requires_sequential}
                    onChange={(e) => setFormData({ ...formData, requires_sequential: e.target.checked })}
                    className="w-4 h-4"
                  />
                  <span>Must complete in order</span>
                </label>

                <label className="flex items-center gap-2 text-gray-300">
                  <input
                    type="checkbox"
                    checked={formData.is_active}
                    onChange={(e) => setFormData({ ...formData, is_active: e.target.checked })}
                    className="w-4 h-4"
                  />
                  <span>Active</span>
                </label>
              </div>

              <div>
                <Label htmlFor="completion_message" className="text-gray-300">Completion Message</Label>
                <Textarea
                  id="completion_message"
                  value={formData.completion_message}
                  onChange={(e) => setFormData({ ...formData, completion_message: e.target.value })}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                  placeholder="Congratulations! You've completed the chain!"
                />
              </div>

              {/* Chain Items */}
              <div className="border-t border-green-500/10 pt-4">
                <div className="flex justify-between items-center mb-4">
                  <Label className="text-gray-300 text-lg">Chain Items</Label>
                  <Button
                    type="button"
                    onClick={addChainItem}
                    className="bg-blue-600 hover:bg-blue-700"
                  >
                    <Plus className="w-4 h-4 mr-2" />
                    Add Item
                  </Button>
                </div>

                <div className="space-y-4">
                  {formData.chain_items.map((item, index) => (
                    <div key={index} className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10">
                      <div className="flex items-start gap-4">
                        <div className="flex-shrink-0 w-8 h-8 bg-green-500/20 rounded-full flex items-center justify-center text-green-400 font-bold">
                          {index + 1}
                        </div>
                        
                        <div className="flex-1 grid md:grid-cols-3 gap-4">
                          <div>
                            <Label className="text-gray-300 text-xs">Type</Label>
                            <Select 
                              value={item.item_type} 
                              onValueChange={(v) => updateChainItem(index, 'item_type', v)}
                            >
                              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                                <SelectItem value="challenge" className="text-gray-200">Challenge</SelectItem>
                                <SelectItem value="target" className="text-gray-200">Target</SelectItem>
                              </SelectContent>
                            </Select>
                          </div>

                          <div>
                            <Label className="text-gray-300 text-xs">Item</Label>
                            <Select 
                              value={item.item_id} 
                              onValueChange={(v) => updateChainItem(index, 'item_id', v)}
                            >
                              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                                <SelectValue placeholder="Select..." />
                              </SelectTrigger>
                              <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                                {item.item_type === 'challenge' ? (
                                  challenges.map(c => (
                                    <SelectItem key={c.id} value={c.id} className="text-gray-200">{c.name}</SelectItem>
                                  ))
                                ) : (
                                  targets.map(t => (
                                    <SelectItem key={t.id} value={t.id} className="text-gray-200">{t.name}</SelectItem>
                                  ))
                                )}
                              </SelectContent>
                            </Select>
                          </div>

                          <div>
                            <Label className="text-gray-300 text-xs">Time Limit (min)</Label>
                            <Input
                              type="number"
                              value={item.time_limit_minutes || 0}
                              onChange={(e) => updateChainItem(index, 'time_limit_minutes', parseInt(e.target.value) || 0)}
                              className="bg-gray-800 border-green-500/20 text-gray-200"
                            />
                          </div>

                          <div className="md:col-span-3">
                            <Label className="text-gray-300 text-xs">Unlock Hint</Label>
                            <Input
                              value={item.unlock_hint || ''}
                              onChange={(e) => updateChainItem(index, 'unlock_hint', e.target.value)}
                              className="bg-gray-800 border-green-500/20 text-gray-200"
                              placeholder="Hint shown when this step unlocks..."
                            />
                          </div>
                        </div>

                        <Button
                          type="button"
                          variant="outline"
                          size="icon"
                          onClick={() => removeChainItem(index)}
                          className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </div>
                    </div>
                  ))}

                  {formData.chain_items.length === 0 && (
                    <div className="text-center py-8 text-gray-500">
                      <LinkIcon className="w-12 h-12 mx-auto mb-2 opacity-50" />
                      <p>No items in chain. Add challenges or targets to build the chain.</p>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex gap-3 pt-4 border-t border-green-500/10">
                <Button type="submit" className="bg-green-600 hover:bg-green-700">
                  <Save className="w-4 h-4 mr-2" />
                  {editingChain ? 'Update' : 'Create'} Chain
                </Button>
                <Button type="button" variant="outline" onClick={resetForm} className="border-gray-600">
                  <X className="w-4 h-4 mr-2" />
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        )}
      </Card>

      {/* Chains List */}
      <div className="grid gap-4">
        {chains.map((chain, index) => (
          <motion.div
            key={chain.id}
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: index * 0.05 }}
          >
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardContent className="p-6">
                <div className="flex justify-between items-start">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <span className="text-2xl">{chain.icon}</span>
                      <h3 className="text-xl font-bold text-gray-200">{chain.name}</h3>
                      <Badge className={difficultyColors[chain.difficulty]}>
                        {chain.difficulty}
                      </Badge>
                      <Badge className="bg-blue-500/20 text-blue-400">
                        {chain.category}
                      </Badge>
                      {!chain.is_active && (
                        <Badge className="bg-gray-500/20 text-gray-400">Inactive</Badge>
                      )}
                    </div>
                    <p className="text-gray-400 text-sm mb-3">{chain.description}</p>
                    
                    <div className="flex flex-wrap gap-3 text-sm text-gray-500 mb-4">
                      <span className="flex items-center gap-1">
                        <Trophy className="w-4 h-4" />
                        {chain.total_points} pts
                      </span>
                      {chain.bonus_points > 0 && (
                        <span className="flex items-center gap-1 text-yellow-400">
                          +{chain.bonus_points} bonus
                        </span>
                      )}
                      {chain.total_dollar_value > 0 && (
                        <span className="flex items-center gap-1 text-green-400">
                          ${chain.total_dollar_value}
                        </span>
                      )}
                      {chain.time_limit_minutes > 0 && (
                        <span className="flex items-center gap-1">
                          <Clock className="w-4 h-4" />
                          {chain.time_limit_minutes} min
                        </span>
                      )}
                      <span>{chain.chain_items?.length || 0} items</span>
                      {chain.requires_sequential && <span>🔒 Sequential</span>}
                    </div>

                    {/* Visual Chain */}
                    <div className="flex items-center gap-2 flex-wrap">
                      {chain.chain_items?.map((item, idx) => (
                        <React.Fragment key={idx}>
                          <div className="px-3 py-1 bg-gray-800/50 rounded border border-green-500/20 text-xs text-gray-300">
                            {getItemName(item)}
                          </div>
                          {idx < chain.chain_items.length - 1 && (
                            <ArrowRight className="w-4 h-4 text-green-400" />
                          )}
                        </React.Fragment>
                      ))}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => handleEdit(chain)}
                      className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                    >
                      <Edit className="w-4 h-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => deleteChainMutation.mutate(chain.id)}
                      className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
