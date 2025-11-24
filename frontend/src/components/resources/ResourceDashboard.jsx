import React, { useState, useEffect } from 'react';
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Zap, Droplet, Factory, TrendingUp, TrendingDown, ShoppingCart, Users, AlertTriangle, CheckCircle } from "lucide-react";
import { motion } from "framer-motion";
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import ResourceTrading from "./ResourceTrading";
import InfrastructureMap from "./InfrastructureMap";

const RESOURCE_ICONS = {
  energy: Zap,
  water: Droplet,
  manufacturing: Factory,
  data: Factory,
  financial: Factory,
  logistics: Factory,
  medical: Factory,
  administrative: Factory,
  food: Factory,
  communications: Factory
};

export default function ResourceDashboard({ team }) {
  const queryClient = useQueryClient();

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
    refetchInterval: 5000, // Update every 5 seconds
  });

  const { data: generators = [] } = useQuery({
    queryKey: ['team-generators', team?.id],
    queryFn: async () => {
      if (!team?.id) return [];
      return await base44.entities.ResourceGenerator.filter({ controlled_by_team_id: team.id });
    },
    enabled: !!team?.id,
    refetchInterval: 5000,
  });

  const { data: allGenerators = [] } = useQuery({
    queryKey: ['all-generators'],
    queryFn: () => base44.entities.ResourceGenerator.list(),
    refetchInterval: 5000,
  });

  const { data: targets = [] } = useQuery({
    queryKey: ['targets'],
    queryFn: () => base44.entities.Target.list(),
  });

  const { data: recentTransactions = [] } = useQuery({
    queryKey: ['resource-transactions', team?.id],
    queryFn: async () => {
      if (!team?.id) return [];
      const sent = await base44.entities.ResourceTransaction.filter({ from_team_id: team.id });
      const received = await base44.entities.ResourceTransaction.filter({ to_team_id: team.id });
      const generated = await base44.entities.ResourceTransaction.filter({ 
        to_team_id: team.id,
        transaction_type: 'generation'
      });
      
      return [...sent, ...received, ...generated]
        .sort((a, b) => new Date(b.created_date) - new Date(a.created_date))
        .slice(0, 20);
    },
    enabled: !!team?.id,
    refetchInterval: 10000,
  });

  const getResourceType = (id) => resourceTypes.find(rt => rt.id === id);
  
  const getInventoryItem = (resourceTypeId) => {
    return inventory.find(inv => inv.resource_type_id === resourceTypeId) || {
      current_amount: 0,
      generation_rate_per_hour: 0,
      consumption_rate_per_hour: 0,
      storage_capacity: 0
    };
  };

  const totalResourceValue = inventory.reduce((sum, inv) => {
    const rt = getResourceType(inv.resource_type_id);
    return sum + (inv.current_amount * (rt?.base_value || 0));
  }, 0);

  const controlledGeneratorsCount = generators.length;
  const totalGeneratorsCount = allGenerators.length;

  return (
    <div className="space-y-6">
      {/* Overview Cards */}
      <div className="grid md:grid-cols-4 gap-4">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <Card className="bg-gradient-to-br from-green-900/20 to-green-800/10 border-green-500/30">
            <CardContent className="p-6">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-xs text-gray-400 uppercase">Total Value</p>
                  <p className="text-3xl font-bold text-green-400">
                    ${totalResourceValue.toFixed(0)}
                  </p>
                </div>
                <div className="p-2 bg-green-500/10 rounded-lg">
                  <TrendingUp className="w-6 h-6 text-green-400" />
                </div>
              </div>
              <p className="text-xs text-gray-500">Resource portfolio value</p>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
        >
          <Card className="bg-gradient-to-br from-blue-900/20 to-blue-800/10 border-blue-500/30">
            <CardContent className="p-6">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-xs text-gray-400 uppercase">Controlled</p>
                  <p className="text-3xl font-bold text-blue-400">
                    {controlledGeneratorsCount}/{totalGeneratorsCount}
                  </p>
                </div>
                <div className="p-2 bg-blue-500/10 rounded-lg">
                  <Factory className="w-6 h-6 text-blue-400" />
                </div>
              </div>
              <p className="text-xs text-gray-500">Infrastructure control</p>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
        >
          <Card className="bg-gradient-to-br from-purple-900/20 to-purple-800/10 border-purple-500/30">
            <CardContent className="p-6">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-xs text-gray-400 uppercase">Generation</p>
                  <p className="text-3xl font-bold text-purple-400">
                    {inventory.reduce((sum, inv) => sum + (inv.generation_rate_per_hour || 0), 0).toFixed(1)}
                  </p>
                </div>
                <div className="p-2 bg-purple-500/10 rounded-lg">
                  <TrendingUp className="w-6 h-6 text-purple-400" />
                </div>
              </div>
              <p className="text-xs text-gray-500">Units per hour</p>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
        >
          <Card className="bg-gradient-to-br from-orange-900/20 to-orange-800/10 border-orange-500/30">
            <CardContent className="p-6">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <p className="text-xs text-gray-400 uppercase">Resources</p>
                  <p className="text-3xl font-bold text-orange-400">
                    {inventory.length}
                  </p>
                </div>
                <div className="p-2 bg-orange-500/10 rounded-lg">
                  <Zap className="w-6 h-6 text-orange-400" />
                </div>
              </div>
              <p className="text-xs text-gray-500">Active resource types</p>
            </CardContent>
          </Card>
        </motion.div>
      </div>

      <Tabs defaultValue="inventory" className="w-full">
        <TabsList className="bg-gray-900/50 border border-green-500/20">
          <TabsTrigger value="inventory" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
            Inventory
          </TabsTrigger>
          <TabsTrigger value="generators" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
            Generators
          </TabsTrigger>
          <TabsTrigger value="trading" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
            Trading
          </TabsTrigger>
          <TabsTrigger value="map" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
            Map
          </TabsTrigger>
        </TabsList>

        <TabsContent value="inventory" className="space-y-4 mt-4">
          <div className="grid gap-4">
            {resourceTypes.map((rt, index) => {
              const inv = getInventoryItem(rt.id);
              const Icon = RESOURCE_ICONS[rt.category] || Factory;
              const storagePercent = rt.storage_capacity_default > 0 
                ? (inv.current_amount / rt.storage_capacity_default) * 100 
                : 0;

              return (
                <motion.div
                  key={rt.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <Card className="bg-gray-900/50 border-green-500/20">
                    <CardContent className="p-6">
                      <div className="flex items-start justify-between mb-4">
                        <div className="flex items-center gap-3">
                          <div className="p-2 bg-gray-800/50 rounded-lg">
                            <Icon className="w-6 h-6 text-green-400" />
                          </div>
                          <div>
                            <h3 className="text-lg font-bold text-gray-200 flex items-center gap-2">
                              {rt.icon} {rt.name}
                            </h3>
                            <Badge className="bg-blue-500/20 text-blue-400 mt-1">
                              {rt.category}
                            </Badge>
                          </div>
                        </div>
                        <div className="text-right">
                          <p className="text-2xl font-bold text-green-400">
                            {inv.current_amount.toFixed(1)} {rt.unit}
                          </p>
                          <p className="text-xs text-gray-500">
                            Value: ${(inv.current_amount * rt.base_value).toFixed(2)}
                          </p>
                        </div>
                      </div>

                      {rt.storage_capacity_default > 0 && (
                        <div className="mb-4">
                          <div className="flex justify-between text-xs text-gray-400 mb-1">
                            <span>Storage</span>
                            <span>{storagePercent.toFixed(0)}% ({inv.current_amount.toFixed(0)}/{rt.storage_capacity_default})</span>
                          </div>
                          <Progress value={storagePercent} className="h-2" />
                        </div>
                      )}

                      <div className="grid grid-cols-3 gap-4 text-sm">
                        <div>
                          <p className="text-gray-500 text-xs">Generation</p>
                          <p className="text-green-400 font-semibold flex items-center gap-1">
                            <TrendingUp className="w-3 h-3" />
                            +{inv.generation_rate_per_hour.toFixed(1)}/hr
                          </p>
                        </div>
                        <div>
                          <p className="text-gray-500 text-xs">Consumption</p>
                          <p className="text-red-400 font-semibold flex items-center gap-1">
                            <TrendingDown className="w-3 h-3" />
                            -{inv.consumption_rate_per_hour.toFixed(1)}/hr
                          </p>
                        </div>
                        <div>
                          <p className="text-gray-500 text-xs">Net Rate</p>
                          <p className={`font-semibold ${
                            (inv.generation_rate_per_hour - inv.consumption_rate_per_hour) >= 0 
                              ? 'text-green-400' 
                              : 'text-red-400'
                          }`}>
                            {(inv.generation_rate_per_hour - inv.consumption_rate_per_hour).toFixed(1)}/hr
                          </p>
                        </div>
                      </div>

                      {rt.decay_rate > 0 && (
                        <div className="mt-3 p-2 bg-yellow-500/10 border border-yellow-500/20 rounded">
                          <p className="text-xs text-yellow-400 flex items-center gap-1">
                            <AlertTriangle className="w-3 h-3" />
                            Decay: {rt.decay_rate}% per hour
                          </p>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}

            {resourceTypes.length === 0 && (
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardContent className="p-12 text-center">
                  <Zap className="w-12 h-12 mx-auto mb-4 text-gray-600 opacity-50" />
                  <p className="text-gray-500">No resources available yet</p>
                  <p className="text-sm text-gray-600 mt-2">Resources will appear when the event starts</p>
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>

        <TabsContent value="generators" className="space-y-4 mt-4">
          <div className="grid gap-4">
            {generators.map((gen, index) => {
              const target = targets.find(t => t.id === gen.target_id);
              const rt = getResourceType(gen.resource_type_id);
              const Icon = rt ? RESOURCE_ICONS[rt.category] || Factory : Factory;

              return (
                <motion.div
                  key={gen.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <Card className="bg-gray-900/50 border-green-500/20">
                    <CardContent className="p-6">
                      <div className="flex items-start justify-between">
                        <div className="flex-1">
                          <div className="flex items-center gap-3 mb-3">
                            <div className="p-2 bg-gray-800/50 rounded-lg">
                              <Icon className="w-6 h-6 text-green-400" />
                            </div>
                            <div>
                              <h3 className="text-lg font-bold text-gray-200">
                                {target?.name || 'Unknown Target'}
                              </h3>
                              <p className="text-sm text-gray-400">
                                Generating {rt?.icon} {rt?.name}
                              </p>
                            </div>
                          </div>

                          <div className="grid grid-cols-3 gap-4 mb-3">
                            <div>
                              <p className="text-xs text-gray-500">Generation Rate</p>
                              <p className="text-green-400 font-semibold">
                                {gen.generation_rate} {rt?.unit}/hr
                              </p>
                            </div>
                            <div>
                              <p className="text-xs text-gray-500">Current Rate</p>
                              <p className="text-cyan-400 font-semibold">
                                {gen.current_rate || 0} {rt?.unit}/hr
                              </p>
                            </div>
                            <div>
                              <p className="text-xs text-gray-500">Efficiency</p>
                              <p className="text-purple-400 font-semibold">
                                {((gen.efficiency_multiplier || 1) * 100).toFixed(0)}%
                              </p>
                            </div>
                          </div>

                          {gen.requires_services && gen.requires_services.length > 0 && (
                            <div className="mb-2">
                              <p className="text-xs text-gray-500 mb-1">Required Services:</p>
                              <div className="flex flex-wrap gap-1">
                                {gen.requires_services.map(service => {
                                  const serviceHealth = target?.scored_services?.find(s => s.name === service);
                                  return (
                                    <Badge 
                                      key={service} 
                                      className={
                                        serviceHealth?.current_status === 'green' 
                                          ? 'bg-green-500/20 text-green-400'
                                          : serviceHealth?.current_status === 'yellow'
                                          ? 'bg-yellow-500/20 text-yellow-400'
                                          : 'bg-red-500/20 text-red-400'
                                      }
                                    >
                                      {service}
                                    </Badge>
                                  );
                                })}
                              </div>
                            </div>
                          )}

                          {gen.bonus_multipliers && gen.bonus_multipliers.length > 0 && (
                            <div>
                              <p className="text-xs text-gray-500 mb-1">Active Bonuses:</p>
                              {gen.bonus_multipliers.map((bonus, idx) => (
                                <p key={idx} className="text-xs text-yellow-400">
                                  ⭐ ×{bonus.multiplier} {bonus.description}
                                </p>
                              ))}
                            </div>
                          )}

                          {gen.denial_of_service_active && (
                            <div className="mt-3 p-2 bg-red-500/10 border border-red-500/30 rounded">
                              <p className="text-sm text-red-400 flex items-center gap-1">
                                <AlertTriangle className="w-4 h-4" />
                                Under Attack - Generation Disabled
                              </p>
                            </div>
                          )}
                        </div>

                        <Badge className="bg-green-500/20 text-green-400">
                          <CheckCircle className="w-3 h-3 mr-1" />
                          Controlled
                        </Badge>
                      </div>
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}

            {generators.length === 0 && (
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardContent className="p-12 text-center">
                  <Factory className="w-12 h-12 mx-auto mb-4 text-gray-600 opacity-50" />
                  <p className="text-gray-500">No generators under your control</p>
                  <p className="text-sm text-gray-600 mt-2">Capture infrastructure to start generating resources</p>
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>

        <TabsContent value="trading" className="mt-4">
          <ResourceTrading team={team} />
        </TabsContent>

        <TabsContent value="map" className="mt-4">
          <InfrastructureMap 
            targets={targets}
            generators={allGenerators}
            controlledGenerators={generators}
            team={team}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
