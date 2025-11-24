import React, { useState, useEffect } from "react";
//import { base44 } from "@/api/base44Client";
import { useQuery } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { 
  User, 
  Trophy, 
  BookOpen, 
  Dumbbell, 
  Target, 
  TrendingUp, 
  Award,
  Clock,
  Zap,
  Shield,
  Star
} from "lucide-react";
import { motion } from "framer-motion";
import { 
  RadarChart, 
  PolarGrid, 
  PolarAngleAxis, 
  PolarRadiusAxis, 
  Radar, 
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend
} from 'recharts';

export default function Profile() {
  const [user, setUser] = useState(null);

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

  const { data: userStats } = useQuery({
    queryKey: ['user-stats', user?.id],
    queryFn: async () => {
      if (!user?.id) return null;
      const stats = await base44.entities.UserStats.filter({ user_id: user.id });
      return stats[0] || null;
    },
    enabled: !!user?.id
  });

  const { data: userTeam } = useQuery({
    queryKey: ['user-team', user?.team_id],
    queryFn: async () => {
      if (!user?.team_id) return null;
      const teams = await base44.entities.Team.filter({ id: user.team_id });
      return teams[0] || null;
    },
    enabled: !!user?.team_id
  });

  if (!user || !userStats) {
    return (
      <div className="min-h-screen p-6 md:p-8 flex items-center justify-center">
        <p className="text-gray-500">Loading profile...</p>
      </div>
    );
  }

  // Prepare skill matrix data for radar chart
  const skillData = Object.entries(userStats.skill_matrix || {}).map(([skill, value]) => ({
    skill: skill.replace('_', ' ').split(' ').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' '),
    proficiency: value
  }));

  // Calculate overall level based on total experience
  const totalExp = 
    (userStats.learning_stats?.modules_completed || 0) * 10 +
    (userStats.practice_stats?.boxes_completed || 0) * 20 +
    (userStats.competition_stats?.challenges_solved || 0) * 15;
  
  const level = Math.floor(totalExp / 100) + 1;
  const expInLevel = totalExp % 100;

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-purple-500/20 to-blue-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-purple-400 to-blue-400 mb-2">
            Player Profile
          </h1>
          <p className="text-gray-400 text-lg">{user.display_name || user.full_name || user.email}</p>
        </div>

        {/* Profile Overview */}
        <div className="grid md:grid-cols-3 gap-6 mb-8">
          <Card className="bg-gray-900/50 border-purple-500/20">
            <CardContent className="p-6">
              <div className="flex items-center gap-4 mb-4">
                <div className="w-16 h-16 bg-gradient-to-br from-purple-500 to-blue-500 rounded-full flex items-center justify-center">
                  <User className="w-8 h-8 text-white" />
                </div>
                <div>
                  <p className="text-2xl font-bold text-purple-400">Level {level}</p>
                  <p className="text-xs text-gray-500">Cybersecurity Practitioner</p>
                </div>
              </div>
              <div>
                <div className="flex justify-between text-xs text-gray-400 mb-1">
                  <span>Progress to Level {level + 1}</span>
                  <span>{expInLevel}/100 XP</span>
                </div>
                <Progress value={expInLevel} className="h-2" />
              </div>
            </CardContent>
          </Card>

          <Card className="bg-gray-900/50 border-green-500/20">
            <CardContent className="p-6">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <Trophy className="w-6 h-6 text-yellow-400" />
                  <span className="text-gray-300">Achievements</span>
                </div>
                <Badge className="bg-yellow-500/20 text-yellow-400 text-lg px-3 py-1">
                  {userStats.achievements?.length || 0}
                </Badge>
              </div>
              <p className="text-xs text-gray-500">Unlocked badges and milestones</p>
            </CardContent>
          </Card>

          {userTeam && (
            <Card className="bg-gray-900/50 border-blue-500/20">
              <CardContent className="p-6">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <Shield className="w-6 h-6 text-blue-400" />
                    <span className="text-gray-300">Team</span>
                  </div>
                  <Badge className="bg-blue-500/20 text-blue-400">
                    #{userTeam.name}
                  </Badge>
                </div>
                <p className="text-xs text-gray-500">{userTeam.total_points} team points</p>
              </CardContent>
            </Card>
          )}
        </div>

        <Tabs defaultValue="overview" className="space-y-6">
          <TabsList className="bg-gray-900/50 border border-green-500/20">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="skills">Skills</TabsTrigger>
            <TabsTrigger value="achievements">Achievements</TabsTrigger>
            <TabsTrigger value="stats">Detailed Stats</TabsTrigger>
          </TabsList>

          <TabsContent value="overview" className="space-y-6">
            {/* Quick Stats Grid */}
            <div className="grid md:grid-cols-4 gap-4">
              <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
                <Card className="bg-gray-900/50 border-green-500/20">
                  <CardContent className="p-6">
                    <div className="flex items-center justify-between mb-2">
                      <BookOpen className="w-8 h-8 text-green-400 opacity-50" />
                    </div>
                    <p className="text-xs text-gray-400 mb-1">Learning Hours</p>
                    <p className="text-3xl font-bold text-green-400">
                      {userStats.learning_stats?.total_hours?.toFixed(1) || 0}
                    </p>
                  </CardContent>
                </Card>
              </motion.div>

              <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
                <Card className="bg-gray-900/50 border-blue-500/20">
                  <CardContent className="p-6">
                    <div className="flex items-center justify-between mb-2">
                      <Dumbbell className="w-8 h-8 text-blue-400 opacity-50" />
                    </div>
                    <p className="text-xs text-gray-400 mb-1">Practice Hours</p>
                    <p className="text-3xl font-bold text-blue-400">
                      {userStats.practice_stats?.total_hours?.toFixed(1) || 0}
                    </p>
                  </CardContent>
                </Card>
              </motion.div>

              <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
                <Card className="bg-gray-900/50 border-purple-500/20">
                  <CardContent className="p-6">
                    <div className="flex items-center justify-between mb-2">
                      <Target className="w-8 h-8 text-purple-400 opacity-50" />
                    </div>
                    <p className="text-xs text-gray-400 mb-1">Challenges Solved</p>
                    <p className="text-3xl font-bold text-purple-400">
                      {userStats.competition_stats?.challenges_solved || 0}
                    </p>
                  </CardContent>
                </Card>
              </motion.div>

              <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}>
                <Card className="bg-gray-900/50 border-yellow-500/20">
                  <CardContent className="p-6">
                    <div className="flex items-center justify-between mb-2">
                      <Zap className="w-8 h-8 text-yellow-400 opacity-50" />
                    </div>
                    <p className="text-xs text-gray-400 mb-1">Learning Streak</p>
                    <p className="text-3xl font-bold text-yellow-400">
                      {userStats.learning_stats?.current_learning_streak_days || 0} days
                    </p>
                  </CardContent>
                </Card>
              </motion.div>
            </div>

            {/* Activity Breakdown */}
            <div className="grid md:grid-cols-3 gap-6">
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-green-400">
                    <BookOpen className="w-5 h-5" />
                    Learning
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Courses Completed</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.learning_stats?.courses_completed || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Modules Completed</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.learning_stats?.modules_completed || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Certificates Earned</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.learning_stats?.certificates_earned || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Longest Streak</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.learning_stats?.longest_learning_streak_days || 0} days
                    </span>
                  </div>
                </CardContent>
              </Card>

              <Card className="bg-gray-900/50 border-blue-500/20">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-blue-400">
                    <Dumbbell className="w-5 h-5" />
                    Practice
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Boxes Completed</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.practice_stats?.boxes_completed || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Total Sessions</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.practice_stats?.total_sessions || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Flags Captured</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.practice_stats?.flags_captured || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Success Rate</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.practice_stats?.success_rate?.toFixed(0) || 0}%
                    </span>
                  </div>
                </CardContent>
              </Card>

              <Card className="bg-gray-900/50 border-purple-500/20">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-purple-400">
                    <Target className="w-5 h-5" />
                    Competition
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Events Participated</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.competition_stats?.events_participated || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Challenges Solved</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.competition_stats?.challenges_solved || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Total Points</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.competition_stats?.total_points || 0}
                    </span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-gray-400">Best Rank</span>
                    <span className="text-gray-200 font-bold">
                      {userStats.competition_stats?.best_rank ? `#${userStats.competition_stats.best_rank}` : 'N/A'}
                    </span>
                  </div>
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          <TabsContent value="skills">
            <div className="grid md:grid-cols-2 gap-6">
              {/* Radar Chart */}
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="text-green-400">Skill Proficiency</CardTitle>
                </CardHeader>
                <CardContent>
                  <ResponsiveContainer width="100%" height={400}>
                    <RadarChart data={skillData}>
                      <PolarGrid stroke="#374151" />
                      <PolarAngleAxis 
                        dataKey="skill" 
                        tick={{ fill: '#9ca3af', fontSize: 12 }}
                      />
                      <PolarRadiusAxis 
                        angle={90} 
                        domain={[0, 100]}
                        tick={{ fill: '#9ca3af' }}
                      />
                      <Radar 
                        name="Proficiency" 
                        dataKey="proficiency" 
                        stroke="#10b981" 
                        fill="#10b981" 
                        fillOpacity={0.3} 
                      />
                    </RadarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              {/* Skill Breakdown */}
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="text-green-400">Skill Breakdown</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  {skillData.map((skill) => (
                    <div key={skill.skill}>
                      <div className="flex justify-between text-sm mb-1">
                        <span className="text-gray-300">{skill.skill}</span>
                        <span className="text-gray-400">{skill.proficiency}/100</span>
                      </div>
                      <Progress 
                        value={skill.proficiency} 
                        className="h-2"
                      />
                    </div>
                  ))}
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          <TabsContent value="achievements">
            <Card className="bg-gray-900/50 border-yellow-500/20">
              <CardHeader>
                <CardTitle className="text-yellow-400 flex items-center gap-2">
                  <Award className="w-6 h-6" />
                  Unlocked Achievements
                </CardTitle>
              </CardHeader>
              <CardContent>
                {userStats.achievements && userStats.achievements.length > 0 ? (
                  <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {userStats.achievements.map((achievement, index) => (
                      <motion.div
                        key={achievement.achievement_id}
                        initial={{ opacity: 0, scale: 0.9 }}
                        animate={{ opacity: 1, scale: 1 }}
                        transition={{ delay: index * 0.05 }}
                      >
                        <div className="p-4 bg-yellow-500/10 border border-yellow-500/30 rounded-lg">
                          <div className="flex items-start gap-3">
                            <Trophy className="w-8 h-8 text-yellow-400 flex-shrink-0" />
                            <div>
                              <h3 className="font-bold text-yellow-400 mb-1">{achievement.title}</h3>
                              <p className="text-xs text-gray-400 mb-2">{achievement.description}</p>
                              <p className="text-xs text-gray-500">
                                Earned {new Date(achievement.earned_date).toLocaleDateString()}
                              </p>
                            </div>
                          </div>
                        </div>
                      </motion.div>
                    ))}
                  </div>
                ) : (
                  <div className="text-center py-12">
                    <Trophy className="w-16 h-16 mx-auto mb-4 text-gray-600 opacity-50" />
                    <p className="text-gray-500">No achievements unlocked yet</p>
                    <p className="text-sm text-gray-600 mt-2">Complete challenges and modules to earn badges!</p>
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="stats">
            <div className="grid gap-6">
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="text-green-400">Activity Summary</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid md:grid-cols-3 gap-6">
                    <div>
                      <p className="text-sm text-gray-400 mb-4">Total Time Invested</p>
                      <div className="space-y-2">
                        <div className="flex justify-between">
                          <span className="text-gray-300 text-sm">Learning</span>
                          <span className="text-green-400 font-bold">
                            {userStats.learning_stats?.total_hours?.toFixed(1) || 0}h
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-gray-300 text-sm">Practice</span>
                          <span className="text-blue-400 font-bold">
                            {userStats.practice_stats?.total_hours?.toFixed(1) || 0}h
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-gray-300 text-sm">Competition</span>
                          <span className="text-purple-400 font-bold">
                            {userStats.competition_stats?.total_hours?.toFixed(1) || 0}h
                          </span>
                        </div>
                        <div className="flex justify-between pt-2 border-t border-gray-700">
                          <span className="text-gray-200 font-bold">Total</span>
                          <span className="text-gray-200 font-bold">
                            {(
                              (userStats.learning_stats?.total_hours || 0) +
                              (userStats.practice_stats?.total_hours || 0) +
                              (userStats.competition_stats?.total_hours || 0)
                            ).toFixed(1)}h
                          </span>
                        </div>
                      </div>
                    </div>

                    <div>
                      <p className="text-sm text-gray-400 mb-4">Completion Rates</p>
                      <div className="space-y-3">
                        <div>
                          <div className="flex justify-between text-xs mb-1">
                            <span className="text-gray-400">Practice Success</span>
                            <span className="text-gray-300">
                              {userStats.practice_stats?.success_rate?.toFixed(0) || 0}%
                            </span>
                          </div>
                          <Progress value={userStats.practice_stats?.success_rate || 0} className="h-2" />
                        </div>
                      </div>
                    </div>

                    <div>
                      <p className="text-sm text-gray-400 mb-4">Rankings</p>
                      <div className="space-y-2">
                        {userStats.competition_stats?.best_rank && (
                          <div className="flex items-center gap-2">
                            <Star className="w-4 h-4 text-yellow-400" />
                            <span className="text-sm text-gray-300">
                              Best Rank: <span className="text-yellow-400 font-bold">#{userStats.competition_stats.best_rank}</span>
                            </span>
                          </div>
                        )}
                        {userStats.competition_stats?.average_rank && (
                          <div className="flex items-center gap-2">
                            <TrendingUp className="w-4 h-4 text-blue-400" />
                            <span className="text-sm text-gray-300">
                              Avg Rank: <span className="text-blue-400 font-bold">#{userStats.competition_stats.average_rank.toFixed(0)}</span>
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </div>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
