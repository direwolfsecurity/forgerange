
import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Label } from "@/components/ui/label"; // Added Label import
import {
  Dumbbell,
  Clock,
  Target as TargetIcon,
  TrendingUp,
  Search,
  Play,
  Pause,
  CheckCircle,
  Terminal,
  Globe,
  Key,
  RefreshCw,
  Power,
  PowerOff,
  Copy,
  ExternalLink,
  Flag
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { format } from "date-fns";
import { useToast } from "@/components/ui/use-toast";
import { useUserStats } from "../components/hooks/useUserStats"; // New import

export default function Practice() {
  const [user, setUser] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeSession, setActiveSession] = useState(null);
  const [selectedTarget, setSelectedTarget] = useState(null);
  const queryClient = useQueryClient();
  const { toast } = useToast();

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  // Replaced original useQuery for userStats with custom hook
  const userStats = useUserStats(user?.id);

  const { data: targets = [] } = useQuery({
    queryKey: ['practice-targets'],
    queryFn: () => base44.entities.Target.list(),
  });

  const { data: recentSessions = [] } = useQuery({
    queryKey: ['practice-sessions', user?.id],
    queryFn: async () => {
      if (!user?.id) return [];
      const sessions = await base44.entities.PracticeSession.filter({ user_id: user.id });
      return sessions.sort((a, b) => new Date(b.session_start) - new Date(a.session_start)).slice(0, 5);
    },
    enabled: !!user?.id
  });

  const { data: activeSessions = [] } = useQuery({
    queryKey: ['active-sessions', user?.id],
    queryFn: async () => {
      if (!user?.id) return [];
      const sessions = await base44.entities.PracticeSession.filter({
        user_id: user.id,
      });
      return sessions.filter(s => !s.session_end);
    },
    enabled: !!user?.id,
    refetchInterval: 10000,
  });

  const startSessionMutation = useMutation({
    mutationFn: async (targetId) => {
      // Check if there's already an active session
      if (activeSessions.length > 0) {
        throw new Error("Please end your current session before starting a new one");
      }

      // Track daily activity
      if (user?.id) {
        userStats.updateLearningStats({
          action: 'daily_activity',
          data: {}
        });
      }

      const session = await base44.entities.PracticeSession.create({
        user_id: user.id,
        target_id: targetId,
        session_start: new Date().toISOString(),
        flags_captured: [],
        tools_used: []
      });

      return session;
    },
    onSuccess: (session, targetId) => {
      setActiveSession(session);
      setSelectedTarget(targets.find(t => t.id === targetId));
      queryClient.invalidateQueries(['active-sessions']);
      queryClient.invalidateQueries(['practice-sessions']);
      toast({
        title: "Practice Session Started",
        description: "Your lab environment is ready. Good luck!",
      });
    },
    onError: (error) => {
      toast({
        title: "Cannot Start Session",
        description: error.message,
        variant: "destructive"
      });
    }
  });

  const endSessionMutation = useMutation({
    mutationFn: async () => {
      const endTime = new Date();
      const startTime = new Date(activeSession.session_start);
      const duration = (endTime - startTime) / (1000 * 60); // minutes

      const flagsCaptured = activeSession.flags_captured?.length || 0;

      const result = await base44.entities.PracticeSession.update(activeSession.id, {
        session_end: endTime.toISOString(),
        duration_minutes: duration
      });

      // Update user stats
      if (user?.id) {
        userStats.updatePracticeStats({
          action: 'session_completed',
          data: {
            duration,
            flagsCaptured
          }
        });

        // Check if target was fully compromised (root flag captured)
        if (selectedTarget && flagsCaptured > 0) {
          const allFlagsCaptured = selectedTarget.flag &&
            activeSession.flags_captured.some(f => f.flag === selectedTarget.flag);

          if (allFlagsCaptured) {
            userStats.updatePracticeStats({
              action: 'box_completed',
              data: {}
            });

            // Award achievements
            const allUserSessions = await base44.entities.PracticeSession.filter({ user_id: user.id });
            const uniqueCompletedTargetIds = new Set();

            for (const session of allUserSessions) {
              const target = targets.find(t => t.id === session.target_id);
              if (target && target.flag && session.flags_captured && session.flags_captured.some(f => f.flag === target.flag)) {
                uniqueCompletedTargetIds.add(target.id);
              }
            }
            const actualCompletedBoxes = uniqueCompletedTargetIds.size;

            if (actualCompletedBoxes === 1) {
              userStats.awardAchievement({
                achievementId: 'first_root',
                title: 'First Root',
                description: 'Compromised your first practice target'
              });
            } else if (actualCompletedBoxes === 10) {
              userStats.awardAchievement({
                achievementId: 'penetration_pro',
                title: 'Penetration Pro',
                description: 'Compromised 10 practice targets'
              });
            }
          }
        }
      }

      return result;
    },
    onSuccess: () => {
      setActiveSession(null);
      setSelectedTarget(null);
      queryClient.invalidateQueries(['active-sessions']);
      queryClient.invalidateQueries(['practice-sessions']);
      queryClient.invalidateQueries(['user-stats']); // Keep this as useUserStats might invalidate this key
      toast({
        title: "Session Ended",
        description: "Your progress has been saved.",
      });
    },
  });

  const submitFlagMutation = useMutation({
    mutationFn: async ({ flag }) => {
      if (!selectedTarget || !activeSession) return { correct: false };

      // Check if flag matches any in the target's associated challenge
      const isCorrect = selectedTarget.flag === flag;

      if (isCorrect) {
        const updatedFlags = [...(activeSession.flags_captured || []), {
          flag: flag,
          timestamp: new Date().toISOString(),
          time_to_capture_minutes: (new Date() - new Date(activeSession.session_start)) / (1000 * 60)
        }];

        await base44.entities.PracticeSession.update(activeSession.id, {
          flags_captured: updatedFlags
        });
      }

      return { correct: isCorrect };
    },
    onSuccess: (data) => {
      if (data.correct) {
        queryClient.invalidateQueries(['active-sessions']);
        toast({
          title: "Flag Captured!",
          description: "Well done! Continue exploring the target.",
        });
      } else {
        toast({
          title: "Incorrect Flag",
          description: "That's not the correct flag. Keep trying!",
          variant: "destructive"
        });
      }
    }
  });

  const copyToClipboard = (text, label) => {
    navigator.clipboard.writeText(text);
    toast({
      title: "Copied!",
      description: `${label} copied to clipboard`,
    });
  };

  const filteredTargets = targets.filter(target =>
    target.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    target.description?.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const difficultyColors = {
    easy: "bg-green-500/20 text-green-400",
    medium: "bg-yellow-500/20 text-yellow-400",
    hard: "bg-orange-500/20 text-orange-400",
    critical: "bg-red-500/20 text-red-400"
  };

  const currentActiveSession = activeSessions[0];
  const currentTarget = currentActiveSession ? targets.find(t => t.id === currentActiveSession.target_id) : selectedTarget;

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        {/* Hero Section */}
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-orange-500/20 to-red-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-orange-400 to-red-400 mb-2">
            Practice Range
          </h1>
          <p className="text-gray-400 text-lg">Sharpen your skills on real-world targets</p>
        </div>

        {/* Stats Dashboard */}
        {userStats && (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-400 mb-1">Practice Hours</p>
                    <p className="text-2xl font-bold text-green-400">
                      {userStats.practice_stats?.total_hours?.toFixed(1) || 0}
                    </p>
                  </div>
                  <Clock className="w-8 h-8 text-green-400 opacity-50" />
                </div>
              </CardContent>
            </Card>

            <Card className="bg-gray-900/50 border-blue-500/20">
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-400 mb-1">Boxes Completed</p>
                    <p className="text-2xl font-bold text-blue-400">
                      {userStats.practice_stats?.boxes_completed || 0}
                    </p>
                  </div>
                  <CheckCircle className="w-8 h-8 text-blue-400 opacity-50" />
                </div>
              </CardContent>
            </Card>

            <Card className="bg-gray-900/50 border-purple-500/20">
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-400 mb-1">Total Sessions</p>
                    <p className="text-2xl font-bold text-purple-400">
                      {userStats.practice_stats?.total_sessions || 0}
                    </p>
                  </div>
                  <Dumbbell className="w-8 h-8 text-purple-400 opacity-50" />
                </div>
              </CardContent>
            </Card>

            <Card className="bg-gray-900/50 border-yellow-500/20">
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-gray-400 mb-1">Success Rate</p>
                    <p className="text-2xl font-bold text-yellow-400">
                      {userStats.practice_stats?.success_rate?.toFixed(0) || 0}%
                    </p>
                  </div>
                  <TrendingUp className="w-8 h-8 text-yellow-400 opacity-50" />
                </div>
              </CardContent>
            </Card>
          </div>
        )}

        {/* Active Session Banner */}
        <AnimatePresence>
          {currentActiveSession && currentTarget && (
            <motion.div
              initial={{ opacity: 0, y: -20 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -20 }}
              className="mb-8"
            >
              <Card className="bg-gradient-to-r from-green-900/30 to-cyan-900/30 border-green-500/30">
                <CardHeader>
                  <CardTitle className="text-2xl text-green-400 flex items-center gap-2">
                    <Terminal className="w-6 h-6" />
                    Active Practice Session
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-6">
                  <div className="grid md:grid-cols-2 gap-6">
                    {/* Target Info */}
                    <div className="space-y-4">
                      <div>
                        <h3 className="text-xl font-bold text-gray-200 mb-2">{currentTarget.name}</h3>
                        <p className="text-sm text-gray-400">{currentTarget.description}</p>
                        <div className="flex gap-2 mt-2">
                          {currentTarget.difficulty && (
                            <Badge className={difficultyColors[currentTarget.difficulty]}>
                              {currentTarget.difficulty}
                            </Badge>
                          )}
                          {currentTarget.os_type && (
                            <Badge variant="outline">
                              {currentTarget.os_type}
                            </Badge>
                          )}
                        </div>
                      </div>

                      <div className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10">
                        <p className="text-xs text-gray-500 uppercase mb-2">Session Info</p>
                        <div className="space-y-2 text-sm">
                          <div className="flex justify-between">
                            <span className="text-gray-400">Started:</span>
                            <span className="text-gray-200">{format(new Date(currentActiveSession.session_start), 'HH:mm')}</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-gray-400">Duration:</span>
                            <span className="text-gray-200">
                              {Math.floor((new Date() - new Date(currentActiveSession.session_start)) / 60000)} min
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-gray-400">Flags Captured:</span>
                            <span className="text-green-400 font-bold">
                              {currentActiveSession.flags_captured?.length || 0}
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Connection Details */}
                    <div className="space-y-4">
                      <div>
                        <h4 className="text-sm font-semibold text-gray-300 mb-3 flex items-center gap-2">
                          <Key className="w-4 h-4" />
                          Connection Details
                        </h4>

                        {/* IP Address */}
                        {currentTarget.ip_address && (
                          <div className="mb-3">
                            <Label className="text-xs text-gray-500">Target IP Address</Label>
                            <div className="flex gap-2 mt-1">
                              <div className="flex-1 p-2 bg-gray-800 rounded border border-green-500/20 font-mono text-green-400">
                                {currentTarget.ip_address}
                              </div>
                              <Button
                                variant="outline"
                                size="icon"
                                onClick={() => copyToClipboard(currentTarget.ip_address, "IP Address")}
                                className="border-green-500/30"
                              >
                                <Copy className="w-4 h-4" />
                              </Button>
                            </div>
                          </div>
                        )}

                        {/* SSH Access */}
                        {currentTarget.user_username && (
                          <div className="mb-3">
                            <Label className="text-xs text-gray-500">SSH Command</Label>
                            <div className="flex gap-2 mt-1">
                              <div className="flex-1 p-2 bg-gray-800 rounded border border-green-500/20 font-mono text-sm text-green-400 overflow-x-auto">
                                ssh {currentTarget.user_username}@{currentTarget.ip_address}
                              </div>
                              <Button
                                variant="outline"
                                size="icon"
                                onClick={() => copyToClipboard(`ssh ${currentTarget.user_username}@${currentTarget.ip_address}`, "SSH Command")}
                                className="border-green-500/30"
                              >
                                <Copy className="w-4 h-4" />
                              </Button>
                            </div>
                          </div>
                        )}

                        {/* Credentials */}
                        {currentTarget.user_username && currentTarget.user_password && (
                          <div className="p-3 bg-yellow-900/20 border border-yellow-500/30 rounded-lg">
                            <p className="text-xs text-yellow-400 mb-2 font-semibold">Credentials</p>
                            <div className="space-y-1 text-sm">
                              <div className="flex justify-between">
                                <span className="text-gray-400">Username:</span>
                                <span className="text-gray-200 font-mono">{currentTarget.user_username}</span>
                              </div>
                              <div className="flex justify-between">
                                <span className="text-gray-400">Password:</span>
                                <span className="text-gray-200 font-mono">{currentTarget.user_password}</span>
                              </div>
                            </div>
                          </div>
                        )}

                        {/* Web Access */}
                        {currentTarget.ip_address && (
                          <div className="flex gap-2 mt-3">
                            <Button
                              variant="outline"
                              className="flex-1 border-blue-500/30"
                              onClick={() => window.open(`http://${currentTarget.ip_address}`, '_blank')}
                            >
                              <Globe className="w-4 h-4 mr-2" />
                              Open in Browser
                            </Button>
                          </div>
                        )}
                      </div>

                      {/* Flag Submission */}
                      <div className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10">
                        <Label className="text-sm font-semibold text-gray-300 mb-2 block">
                          Submit Flag
                        </Label>
                        <form onSubmit={(e) => {
                          e.preventDefault();
                          const flag = e.target.flag.value;
                          submitFlagMutation.mutate({ flag });
                          e.target.flag.value = '';
                        }} className="flex gap-2">
                          <Input
                            name="flag"
                            placeholder="flag{...}"
                            className="bg-gray-800 border-green-500/20 text-gray-200"
                          />
                          <Button type="submit" className="bg-green-600 hover:bg-green-700">
                            <Flag className="w-4 h-4 mr-2" />
                            Submit
                          </Button>
                        </form>
                      </div>
                    </div>
                  </div>

                  {/* Actions */}
                  <div className="flex gap-3 justify-end pt-4 border-t border-green-500/10">
                    <Button
                      variant="outline"
                      className="border-yellow-500/30 text-yellow-400"
                    >
                      <RefreshCw className="w-4 h-4 mr-2" />
                      Reset Target
                    </Button>
                    <Button
                      onClick={() => endSessionMutation.mutate()}
                      className="bg-red-600 hover:bg-red-700"
                      disabled={endSessionMutation.isPending}
                    >
                      <Pause className="w-4 h-4 mr-2" />
                      End Session
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Search */}
        {!currentActiveSession && (
          <>
            <div className="mb-6">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-500" />
                <Input
                  placeholder="Search practice targets..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-10 bg-gray-900/50 border-green-500/20 text-gray-200"
                />
              </div>
            </div>

            {/* Targets Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {filteredTargets.map((target, index) => (
                <motion.div
                  key={target.id}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <Card className="bg-gray-900/50 border-green-500/20 hover:border-green-500/40 transition-all duration-300">
                    <CardHeader className="border-b border-green-500/10">
                      <div className="flex justify-between items-start">
                        <CardTitle className="text-lg text-gray-200">{target.name}</CardTitle>
                        {target.difficulty && (
                          <Badge className={difficultyColors[target.difficulty]}>
                            {target.difficulty}
                          </Badge>
                        )}
                      </div>
                    </CardHeader>
                    <CardContent className="p-4">
                      <p className="text-sm text-gray-400 mb-4 line-clamp-2">
                        {target.description || 'Practice target'}
                      </p>

                      <div className="space-y-2 mb-4">
                        {target.os_type && (
                          <div className="text-sm text-gray-500">
                            <span className="font-medium">OS:</span> {target.os_type}
                          </div>
                        )}
                        {target.cvss_score && (
                          <div className="text-sm text-gray-500">
                            <span className="font-medium">CVSS:</span> {target.cvss_score.toFixed(1)}
                          </div>
                        )}
                        {target.ip_address && (
                          <div className="text-sm text-gray-500">
                            <span className="font-medium">IP:</span> {target.ip_address}
                          </div>
                        )}
                      </div>

                      <Button
                        className="w-full bg-green-600 hover:bg-green-700"
                        onClick={() => startSessionMutation.mutate(target.id)}
                        disabled={!!currentActiveSession || startSessionMutation.isPending}
                      >
                        <Play className="w-4 h-4 mr-2" />
                        Start Practice Session
                      </Button>
                    </CardContent>
                  </Card>
                </motion.div>
              ))}
            </div>
          </>
        )}

        {/* Recent Sessions */}
        {recentSessions.length > 0 && (
          <Card className="mt-8 bg-gray-900/50 border-green-500/20">
            <CardHeader>
              <CardTitle className="text-green-400">Recent Practice Sessions</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {recentSessions.map((session) => (
                  <div
                    key={session.id}
                    className="flex justify-between items-center p-3 bg-gray-800/50 rounded-lg"
                  >
                    <div>
                      <p className="text-gray-200 font-medium">
                        {targets.find(t => t.id === session.target_id)?.name || 'Unknown Target'}
                      </p>
                      <p className="text-sm text-gray-500">
                        {format(new Date(session.session_start), 'MMM d, HH:mm')}
                      </p>
                    </div>
                    <div className="text-right">
                      {session.duration_minutes && (
                        <p className="text-sm text-gray-400">
                          {session.duration_minutes.toFixed(0)} min
                        </p>
                      )}
                      {session.flags_captured?.length > 0 && (
                        <Badge className="bg-green-500/20 text-green-400 mt-1">
                          {session.flags_captured.length} flags
                        </Badge>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
