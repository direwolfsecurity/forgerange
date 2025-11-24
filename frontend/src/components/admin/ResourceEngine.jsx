import React, { useState, useEffect } from 'react';
//import { base44 } from "@/api/base44Client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Play, Pause, Zap, CheckCircle, XCircle, AlertTriangle, Clock, Activity } from "lucide-react";
import { useToast } from "@/components/ui/use-toast";
import { motion } from "framer-motion";

export default function ResourceEngine() {
  const [isRunning, setIsRunning] = useState(false);
  const [lastRun, setLastRun] = useState(null);
  const [engineStats, setEngineStats] = useState({
    checksPerformed: 0,
    resourcesGenerated: 0,
    controlChanges: 0,
    errors: 0
  });
  
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const { data: targets = [] } = useQuery({
    queryKey: ['targets'],
    queryFn: () => base44.entities.Target.list(),
  });

  const { data: generators = [] } = useQuery({
    queryKey: ['resource-generators'],
    queryFn: () => base44.entities.ResourceGenerator.list(),
  });

  const { data: resourceTypes = [] } = useQuery({
    queryKey: ['resource-types'],
    queryFn: () => base44.entities.ResourceType.list(),
  });

  const { data: teams = [] } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list(),
  });

  // Service check simulation
  const performServiceCheck = async (target, service) => {
    try {
      // In a real implementation, this would make actual network calls
      // For now, we simulate based on service_integrity_flag
      const isHealthy = target.service_integrity_flag !== false;
      
      // Simulate some randomness for realism
      const randomFactor = Math.random();
      let status = 'green';
      let responseTime = Math.floor(Math.random() * 100) + 10;
      
      if (!isHealthy) {
        if (randomFactor < 0.7) {
          status = 'red';
          responseTime = 0;
        } else if (randomFactor < 0.9) {
          status = 'yellow';
          responseTime = Math.floor(Math.random() * 500) + 200;
        }
      } else {
        if (randomFactor < 0.05) {
          status = 'yellow';
          responseTime = Math.floor(Math.random() * 300) + 150;
        }
      }

      // Create service check log
      const checkLog = await base44.entities.ServiceCheckLog.create({
        target_id: target.id,
        service_name: service.name,
        check_type: 'port_scan',
        status: status,
        response_time_ms: responseTime,
        details: status === 'green' ? 'Service is healthy' : 
                 status === 'yellow' ? 'Service degraded' : 
                 'Service unreachable'
      });

      // Update service status on target
      const updatedServices = (target.scored_services || []).map(s => {
        if (s.name === service.name) {
          return {
            ...s,
            current_status: status,
            last_check_timestamp: new Date().toISOString()
          };
        }
        return s;
      });

      await base44.entities.Target.update(target.id, {
        scored_services: updatedServices,
        last_health_check: new Date().toISOString()
      });

      return { success: true, status, checkLog };
    } catch (error) {
      console.error('Service check error:', error);
      return { success: false, error: error.message };
    }
  };

  // Determine control based on service health
  const determineControl = (target) => {
    if (!target.scored_services || target.scored_services.length === 0) {
      return null;
    }

    const scoredServices = target.scored_services.filter(s => s.is_scored);
    if (scoredServices.length === 0) return null;

    const greenCount = scoredServices.filter(s => s.current_status === 'green').length;
    const yellowCount = scoredServices.filter(s => s.current_status === 'yellow').length;
    const redCount = scoredServices.filter(s => s.current_status === 'red').length;

    const healthPercentage = (greenCount + (yellowCount * 0.5)) / scoredServices.length;

    // Determine which team controls this based on service health
    // In reality, you'd track which team last authenticated/captured it
    // For now, we use a simple heuristic: if >50% healthy, it's controlled
    
    if (healthPercentage >= 0.8) {
      return { controlled: true, efficiency: 1.0 };
    } else if (healthPercentage >= 0.5) {
      return { controlled: true, efficiency: healthPercentage };
    } else if (healthPercentage >= 0.2) {
      return { controlled: true, efficiency: 0.3 };
    } else {
      return { controlled: false, efficiency: 0 };
    }
  };

  // Generate resources
  const generateResources = async (generator, timeDeltaMinutes) => {
    try {
      const target = targets.find(t => t.id === generator.target_id);
      if (!target) return { success: false, error: 'Target not found' };

      const controlInfo = determineControl(target);
      if (!controlInfo || !controlInfo.controlled || !generator.controlled_by_team_id) {
        return { success: false, error: 'No team control' };
      }

      const efficiency = controlInfo.efficiency;
      const baseRate = generator.generation_rate;
      const actualRate = baseRate * efficiency * (generator.efficiency_multiplier || 1);
      
      // Calculate resources generated
      const hoursElapsed = timeDeltaMinutes / 60;
      const resourcesGenerated = actualRate * hoursElapsed;

      if (resourcesGenerated <= 0) {
        return { success: false, error: 'No resources generated' };
      }

      // Update generator
      await base44.entities.ResourceGenerator.update(generator.id, {
        current_rate: actualRate,
        total_generated: (generator.total_generated || 0) + resourcesGenerated,
        efficiency_multiplier: efficiency
      });

      // Update team inventory
      const inventory = await base44.entities.TeamResourceInventory.filter({
        team_id: generator.controlled_by_team_id,
        resource_type_id: generator.resource_type_id
      });

      if (inventory.length > 0) {
        const inv = inventory[0];
        const newAmount = inv.current_amount + resourcesGenerated;
        const cappedAmount = inv.storage_capacity > 0 ? 
          Math.min(newAmount, inv.storage_capacity) : newAmount;

        await base44.entities.TeamResourceInventory.update(inv.id, {
          current_amount: cappedAmount,
          total_generated: (inv.total_generated || 0) + resourcesGenerated,
          generation_rate_per_hour: actualRate,
          last_updated: new Date().toISOString()
        });
      } else {
        // Create new inventory entry
        await base44.entities.TeamResourceInventory.create({
          team_id: generator.controlled_by_team_id,
          resource_type_id: generator.resource_type_id,
          current_amount: resourcesGenerated,
          total_generated: resourcesGenerated,
          generation_rate_per_hour: actualRate,
          last_updated: new Date().toISOString()
        });
      }

      // Log transaction
      await base44.entities.ResourceTransaction.create({
        to_team_id: generator.controlled_by_team_id,
        resource_type_id: generator.resource_type_id,
        amount: resourcesGenerated,
        transaction_type: 'generation',
        generator_id: generator.id,
        target_id: target.id,
        metadata: {
          efficiency: efficiency,
          base_rate: baseRate,
          actual_rate: actualRate,
          time_delta_minutes: timeDeltaMinutes
        }
      });

      return { 
        success: true, 
        amount: resourcesGenerated,
        rate: actualRate,
        efficiency: efficiency 
      };
    } catch (error) {
      console.error('Resource generation error:', error);
      return { success: false, error: error.message };
    }
  };

  // Main engine cycle
  const runEngineCycle = async () => {
    const cycleStart = new Date();
    let checks = 0, resources = 0, errors = 0;

    try {
      // 1. Perform service checks on all targets
      for (const target of targets) {
        if (target.scored_services && target.scored_services.length > 0) {
          for (const service of target.scored_services.filter(s => s.is_scored)) {
            const result = await performServiceCheck(target, service);
            if (result.success) {
              checks++;
            } else {
              errors++;
            }
          }
        }
      }

      // 2. Calculate time since last run
      const timeDelta = lastRun ? 
        (cycleStart.getTime() - lastRun.getTime()) / (1000 * 60) : 
        5; // Default 5 minutes if first run

      // 3. Generate resources for all active generators
      for (const generator of generators.filter(g => g.is_active)) {
        const result = await generateResources(generator, timeDelta);
        if (result.success) {
          resources += result.amount;
        } else {
          if (result.error !== 'No team control' && result.error !== 'No resources generated') {
            errors++;
          }
        }
      }

      // 4. Handle resource decay
      const allInventory = await base44.entities.TeamResourceInventory.list();
      for (const inv of allInventory) {
        const resourceType = resourceTypes.find(rt => rt.id === inv.resource_type_id);
        if (resourceType && resourceType.decay_rate > 0) {
          const decayAmount = inv.current_amount * (resourceType.decay_rate / 100) * (timeDelta / 60);
          if (decayAmount > 0) {
            await base44.entities.TeamResourceInventory.update(inv.id, {
              current_amount: Math.max(0, inv.current_amount - decayAmount)
            });

            await base44.entities.ResourceTransaction.create({
              from_team_id: inv.team_id,
              resource_type_id: inv.resource_type_id,
              amount: decayAmount,
              transaction_type: 'decay',
              metadata: {
                decay_rate: resourceType.decay_rate,
                time_delta_minutes: timeDelta
              }
            });
          }
        }
      }

      setLastRun(cycleStart);
      setEngineStats(prev => ({
        checksPerformed: prev.checksPerformed + checks,
        resourcesGenerated: prev.resourcesGenerated + resources,
        controlChanges: prev.controlChanges,
        errors: prev.errors + errors
      }));

      queryClient.invalidateQueries(['targets']);
      queryClient.invalidateQueries(['resource-generators']);
      queryClient.invalidateQueries(['team-inventory']);

      toast({
        title: "Engine Cycle Complete",
        description: `Performed ${checks} checks, generated ${resources.toFixed(2)} resources`,
      });

    } catch (error) {
      console.error('Engine cycle error:', error);
      toast({
        title: "Engine Error",
        description: error.message,
        variant: "destructive"
      });
      setIsRunning(false);
    }
  };

  // Auto-run every 5 minutes when active
  useEffect(() => {
    if (!isRunning) return;

    runEngineCycle();
    const interval = setInterval(() => {
      runEngineCycle();
    }, 5 * 60 * 1000); // 5 minutes

    return () => clearInterval(interval);
  }, [isRunning, targets, generators, resourceTypes]);

  const toggleEngine = () => {
    setIsRunning(!isRunning);
    if (!isRunning) {
      toast({
        title: "Resource Engine Started",
        description: "Service checks and resource generation are now active",
      });
    } else {
      toast({
        title: "Resource Engine Stopped",
        description: "Service checks and resource generation are paused",
      });
    }
  };

  return (
    <div className="space-y-6">
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <div>
              <CardTitle className="text-green-400 flex items-center gap-2">
                <Activity className="w-5 h-5" />
                Resource Generation Engine
              </CardTitle>
              <p className="text-sm text-gray-400 mt-1">
                Monitors service health and generates resources for controlling teams
              </p>
            </div>
            <div className="flex items-center gap-3">
              {isRunning && (
                <Badge className="bg-green-500/20 text-green-400 flex items-center gap-1">
                  <div className="w-2 h-2 bg-green-400 rounded-full animate-pulse"></div>
                  Running
                </Badge>
              )}
              <Button
                onClick={toggleEngine}
                className={isRunning ? 'bg-red-600 hover:bg-red-700' : 'bg-green-600 hover:bg-green-700'}
              >
                {isRunning ? (
                  <>
                    <Pause className="w-4 h-4 mr-2" />
                    Stop Engine
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4 mr-2" />
                    Start Engine
                  </>
                )}
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <Alert className="mb-4 bg-blue-900/20 border-blue-500/30">
            <AlertDescription className="text-blue-400">
              The engine runs every 5 minutes to check service health, determine control, and generate resources.
              Keep this page open while running events.
            </AlertDescription>
          </Alert>

          {lastRun && (
            <div className="flex items-center gap-2 text-sm text-gray-400 mb-4">
              <Clock className="w-4 h-4" />
              <span>Last run: {lastRun.toLocaleTimeString()}</span>
            </div>
          )}

          <div className="grid md:grid-cols-4 gap-4">
            <Card className="bg-gray-800/50 border-green-500/10">
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs text-gray-400">Service Checks</p>
                    <p className="text-2xl font-bold text-green-400">
                      {engineStats.checksPerformed}
                    </p>
                  </div>
                  <CheckCircle className="w-8 h-8 text-green-400 opacity-50" />
                </div>
              </CardContent>
            </Card>

            <Card className="bg-gray-800/50 border-green-500/10">
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs text-gray-400">Resources Gen.</p>
                    <p className="text-2xl font-bold text-blue-400">
                      {engineStats.resourcesGenerated.toFixed(0)}
                    </p>
                  </div>
                  <Zap className="w-8 h-8 text-blue-400 opacity-50" />
                </div>
              </CardContent>
            </Card>

            <Card className="bg-gray-800/50 border-green-500/10">
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs text-gray-400">Control Changes</p>
                    <p className="text-2xl font-bold text-yellow-400">
                      {engineStats.controlChanges}
                    </p>
                  </div>
                  <AlertTriangle className="w-8 h-8 text-yellow-400 opacity-50" />
                </div>
              </CardContent>
            </Card>

            <Card className="bg-gray-800/50 border-green-500/10">
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs text-gray-400">Errors</p>
                    <p className="text-2xl font-bold text-red-400">
                      {engineStats.errors}
                    </p>
                  </div>
                  <XCircle className="w-8 h-8 text-red-400 opacity-50" />
                </div>
              </CardContent>
            </Card>
          </div>
        </CardContent>
      </Card>

      {/* Active Generators Status */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <CardTitle className="text-green-400">Active Generators</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {generators.filter(g => g.is_active && g.controlled_by_team_id).map((gen, index) => {
              const target = targets.find(t => t.id === gen.target_id);
              const resourceType = resourceTypes.find(rt => rt.id === gen.resource_type_id);
              const team = teams.find(t => t.id === gen.controlled_by_team_id);

              return (
                <motion.div
                  key={gen.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                  className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10"
                >
                  <div className="flex justify-between items-start">
                    <div>
                      <p className="font-bold text-gray-200">{target?.name || 'Unknown Target'}</p>
                      <p className="text-sm text-gray-400">
                        Generating {resourceType?.name || 'Unknown'} • {gen.current_rate?.toFixed(2) || 0} {resourceType?.unit}/hr
                      </p>
                      <Badge className="mt-2 bg-blue-500/20 text-blue-400">
                        Controlled by: {team?.name || 'Unknown Team'}
                      </Badge>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-gray-500">Efficiency</p>
                      <p className="text-lg font-bold text-green-400">
                        {((gen.efficiency_multiplier || 1) * 100).toFixed(0)}%
                      </p>
                    </div>
                  </div>
                </motion.div>
              );
            })}
            
            {generators.filter(g => g.is_active && g.controlled_by_team_id).length === 0 && (
              <p className="text-center text-gray-500 py-8">
                No active generators with team control
              </p>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
