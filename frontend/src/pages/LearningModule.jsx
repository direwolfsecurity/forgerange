
import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Progress } from "@/components/ui/progress";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { 
  BookOpen, 
  Clock, 
  CheckCircle2, 
  Eye, 
  EyeOff, 
  Lightbulb, 
  Play, 
  Video,
  ExternalLink,
  Flag,
  Award,
  Target as TargetIcon
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { Link } from "react-router-dom";
import { createPageUrl } from "@/utils";
import ReactMarkdown from 'react-markdown';
import { useToast } from "@/components/ui/use-toast";
import { useUserStats } from "../components/hooks/useUserStats";

export default function LearningModule() {
  const [user, setUser] = useState(null);
  const [flag, setFlag] = useState('');
  const [revealedHints, setRevealedHints] = useState([]);
  const [showWalkthrough, setShowWalkthrough] = useState(false);
  const [startTime] = useState(new Date());
  const [elapsedMinutes, setElapsedMinutes] = useState(0);
  
  const urlParams = new URLSearchParams(window.location.search);
  const moduleId = urlParams.get('id');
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

  const userStats = useUserStats(user?.id);

  // Timer for elapsed time
  useEffect(() => {
    const interval = setInterval(() => {
      const now = new Date();
      const minutes = Math.floor((now - startTime) / 60000);
      setElapsedMinutes(minutes);
    }, 60000); // Update every minute

    return () => clearInterval(interval);
  }, [startTime]);

  const { data: module } = useQuery({
    queryKey: ['learning-module', moduleId],
    queryFn: async () => {
      const modules = await base44.entities.LearningModule.filter({ id: moduleId });
      return modules[0];
    },
    enabled: !!moduleId
  });

  const { data: progress, refetch: refetchProgress } = useQuery({
    queryKey: ['module-progress', moduleId, user?.id],
    queryFn: async () => {
      if (!user?.id || !moduleId) return null;
      const progressRecords = await base44.entities.PlayerProgress.filter({
        user_id: user.id,
        entity_id: moduleId,
        entity_type: 'learning_module',
        context: 'learning'
      });
      return progressRecords[0] || null;
    },
    enabled: !!user?.id && !!moduleId
  });

  const { data: challenge } = useQuery({
    queryKey: ['challenge', module?.challenge_id],
    queryFn: async () => {
      if (!module?.challenge_id) return null;
      const challenges = await base44.entities.Challenge.filter({ id: module.challenge_id });
      return challenges[0];
    },
    enabled: !!module?.challenge_id
  });

  const { data: target } = useQuery({
    queryKey: ['target', module?.target_id],
    queryFn: async () => {
      if (!module?.target_id) return null;
      const targets = await base44.entities.Target.filter({ id: module.target_id });
      return targets[0];
    },
    enabled: !!module?.target_id
  });

  const startModuleMutation = useMutation({
    mutationFn: async () => {
      // Track daily activity
      if (user?.id) {
        userStats.updateLearningStats({ 
          action: 'daily_activity',
          data: {}
        });
      }
      
      return await base44.entities.PlayerProgress.create({
        user_id: user.id,
        entity_id: moduleId,
        entity_type: 'learning_module',
        context: 'learning',
        status: 'in_progress',
        started_at: new Date().toISOString(),
        completion_percentage: 0
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['module-progress']);
      toast({ title: "Module Started", description: "Good luck with your learning!" });
    }
  });

  const updateProgressMutation = useMutation({
    mutationFn: async ({ progressId, updates }) => {
      return await base44.entities.PlayerProgress.update(progressId, updates);
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['module-progress']);
    }
  });

  const completeModuleMutation = useMutation({
    mutationFn: async () => {
      const updates = {
        status: 'completed',
        completion_percentage: 100,
        completed_at: new Date().toISOString(),
        time_spent_minutes: (progress?.time_spent_minutes || 0) + elapsedMinutes
      };
      
      if (progress?.id) {
        const result = await base44.entities.PlayerProgress.update(progress.id, updates);
        
        // Update user stats
        if (user?.id && module) { // Ensure module data is available
          userStats.updateLearningStats({
            action: 'module_completed',
            data: {
              timeSpent: elapsedMinutes,
              moduleId: moduleId,
              moduleDifficulty: module.difficulty
            }
          });
          
          // Update skill matrix based on module skills
          if (module.skills_covered && module.skills_covered.length > 0) {
            const skillMapping = {
              'web': 'web_security',
              'crypto': 'cryptography',
              'forensics': 'forensics',
              'pwn': 'exploitation',
              'reverse': 'reverse_engineering',
              'network': 'network_security',
              'cloud': 'cloud_security',
              'mobile': 'mobile_security'
            };
            
            module.skills_covered.forEach(skill => {
              const mappedSkill = skillMapping[skill.toLowerCase()];
              if (mappedSkill) {
                const increment = module.difficulty === 'beginner' ? 5 :
                                module.difficulty === 'intermediate' ? 10 :
                                module.difficulty === 'advanced' ? 15 : 20;
                
                userStats.updateSkillMatrix({
                  category: mappedSkill,
                  increment
                });
              }
            });
          }
          
          // Check for achievements
          const completedCount = (await base44.entities.PlayerProgress.filter({
            user_id: user.id,
            entity_type: 'learning_module',
            status: 'completed'
          })).length;
          
          if (completedCount === 1) {
            userStats.awardAchievement({
              achievementId: 'first_module',
              title: 'First Steps',
              description: 'Completed your first learning module',
              image: '/achievements/first_steps.png' // Example image path
            });
          } else if (completedCount === 10) {
            userStats.awardAchievement({
              achievementId: 'dedicated_learner',
              title: 'Dedicated Learner',
              description: 'Completed 10 learning modules',
              image: '/achievements/dedicated_learner.png'
            });
          } else if (completedCount === 50) {
            userStats.awardAchievement({
              achievementId: 'knowledge_master',
              title: 'Knowledge Master',
              description: 'Completed 50 learning modules',
              image: '/achievements/knowledge_master.png'
            });
          }
        }
        
        return result;
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['module-progress']);
      queryClient.invalidateQueries(['course-progress']);
      toast({ 
        title: "Module Completed!", 
        description: "Great job! You've completed this learning module.",
      });
    }
  });

  const submitFlagMutation = useMutation({
    mutationFn: async (submittedFlag) => {
      if (!challenge) return { correct: false };
      
      const isCorrect = submittedFlag.trim() === challenge.flag.trim();
      
      if (isCorrect && progress?.id) {
        const updates = {
          completion_percentage: 100,
          flags_captured: [...(progress.flags_captured || []), challenge.flag]
        };
        await base44.entities.PlayerProgress.update(progress.id, updates);

        if (user?.id) {
          userStats.updateLearningStats({
            action: 'flag_captured',
            data: {
              challengeId: challenge.id,
              moduleId: moduleId
            }
          });
        }
      }
      
      return { correct: isCorrect };
    },
    onSuccess: (data) => {
      if (data.correct) {
        queryClient.invalidateQueries(['module-progress']);
        toast({ 
          title: "Correct Flag!", 
          description: "Well done! You've captured the flag.",
        });
        setFlag('');
      } else {
        toast({ 
          title: "Incorrect Flag", 
          description: "That's not the correct flag. Keep trying!",
          variant: "destructive"
        });
      }
    }
  });

  const revealHint = (hintIndex) => {
    if (!revealedHints.includes(hintIndex)) {
      setRevealedHints([...revealedHints, hintIndex]);
      
      if (progress?.id) {
        updateProgressMutation.mutate({
          progressId: progress.id,
          updates: {
            hints_used: (progress.hints_used || 0) + 1
          }
        });
      }
      if (user?.id) {
        userStats.updateLearningStats({
          action: 'hint_used',
          data: {
            moduleId: moduleId,
            hintIndex: hintIndex
          }
        });
      }
    }
  };

  const toggleWalkthrough = () => {
    const newValue = !showWalkthrough;
    setShowWalkthrough(newValue);
    
    if (newValue && progress?.id && !progress.walkthrough_viewed) {
      updateProgressMutation.mutate({
        progressId: progress.id,
        updates: {
          walkthrough_viewed: true
        }
      });
      if (user?.id) {
        userStats.updateLearningStats({
          action: 'walkthrough_viewed',
          data: {
            moduleId: moduleId
          }
        });
      }
    }
  };

  const handleComplete = () => {
    completeModuleMutation.mutate();
  };

  const difficultyColors = {
    beginner: "bg-green-500/20 text-green-400",
    intermediate: "bg-yellow-500/20 text-yellow-400",
    advanced: "bg-orange-500/20 text-orange-400",
    expert: "bg-red-500/20 text-red-400"
  };

  if (!module) {
    return (
      <div className="min-h-screen p-6 md:p-8 flex items-center justify-center">
        <p className="text-gray-500">Loading module...</p>
      </div>
    );
  }

  const canComplete = () => {
    if (module.completion_criteria?.requires_flag && (!progress?.flags_captured || progress.flags_captured.length === 0)) {
      return false;
    }
    if (module.completion_criteria?.minimum_time_minutes && elapsedMinutes < module.completion_criteria.minimum_time_minutes) {
      return false;
    }
    return true;
  };

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-6xl mx-auto">
        {/* Module Header */}
        <div className="mb-6">
          <Button 
            variant="outline" 
            className="mb-4 border-gray-600"
            onClick={() => window.history.back()}
          >
            ← Back
          </Button>

          <div className="flex justify-between items-start mb-4">
            <div className="flex-1">
              <h1 className="text-3xl font-bold text-gray-200 mb-2">{module.title}</h1>
              <p className="text-gray-400 mb-4">{module.description}</p>
              
              <div className="flex flex-wrap gap-3 mb-4">
                <Badge className="bg-blue-500/20 text-blue-400">
                  {module.module_type}
                </Badge>
                <Badge className={difficultyColors[module.difficulty]}>
                  {module.difficulty}
                </Badge>
                {module.estimated_minutes && (
                  <Badge variant="outline" className="flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {module.estimated_minutes} min
                  </Badge>
                )}
                {module.skills_covered && module.skills_covered.length > 0 && (
                  module.skills_covered.map(skill => (
                    <Badge key={skill} variant="outline" className="flex items-center gap-1">
                      {skill}
                    </Badge>
                  ))
                )}
              </div>

              {progress && (
                <div className="flex items-center gap-4">
                  <div className="flex items-center gap-2">
                    <Clock className="w-4 h-4 text-gray-500" />
                    <span className="text-sm text-gray-400">
                      {elapsedMinutes} min elapsed
                    </span>
                  </div>
                  {progress.hints_used > 0 && (
                    <div className="flex items-center gap-2">
                      <Lightbulb className="w-4 h-4 text-yellow-500" />
                      <span className="text-sm text-gray-400">
                        {progress.hints_used} hints used
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>

            {progress?.status === 'completed' ? (
              <Badge className="bg-green-500/20 text-green-400 text-lg px-4 py-2">
                <CheckCircle2 className="w-5 h-5 mr-2" />
                Completed
              </Badge>
            ) : !progress ? (
              <Button 
                onClick={() => startModuleMutation.mutate()}
                className="bg-green-600 hover:bg-green-700"
                size="lg"
              >
                <Play className="w-5 h-5 mr-2" />
                Start Module
              </Button>
            ) : null}
          </div>

          {progress && progress.status !== 'completed' && (
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardContent className="p-4">
                <div className="flex justify-between items-center mb-2">
                  <span className="text-sm text-gray-400">Progress</span>
                  <span className="text-sm font-bold text-green-400">
                    {progress.completion_percentage || 0}%
                  </span>
                </div>
                <Progress value={progress.completion_percentage || 0} className="h-2" />
              </CardContent>
            </Card>
          )}
        </div>

        {/* Target/Challenge Info */}
        {(target || challenge) && (
          <Alert className="mb-6 bg-blue-900/20 border-blue-500/30">
            <AlertDescription>
              <div className="flex items-start gap-3">
                <TargetIcon className="w-5 h-5 text-blue-400 flex-shrink-0 mt-0.5" />
                <div>
                  {target && (
                    <div className="mb-2">
                      <p className="font-bold text-blue-400">Target System</p>
                      <p className="text-gray-300">{target.name} - {target.ip_address}</p>
                      {target.user_username && (
                        <p className="text-sm text-gray-400 mt-1">
                          Credentials: {target.user_username} / {target.user_password}
                        </p>
                      )}
                    </div>
                  )}
                  {challenge && (
                    <div>
                      <p className="font-bold text-blue-400">Associated Challenge</p>
                      <p className="text-gray-300">{challenge.name} - {challenge.points} points</p>
                      {challenge.category && (
                        <Badge variant="outline" className="mt-1">
                          Category: {challenge.category}
                        </Badge>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </AlertDescription>
          </Alert>
        )}

        {/* Main Content Tabs */}
        <Tabs defaultValue="lesson" className="space-y-6">
          <TabsList className="bg-gray-900/50 border border-green-500/20">
            {module.content?.theory && <TabsTrigger value="lesson">Lesson</TabsTrigger>}
            {module.content?.lab_guide && <TabsTrigger value="lab">Lab Guide</TabsTrigger>}
            {module.content?.hints && module.content.hints.length > 0 && (
              <TabsTrigger value="hints">Hints</TabsTrigger>
            )}
            {module.content?.video_url && <TabsTrigger value="video">Video</TabsTrigger>}
            {module.content?.resources && module.content.resources.length > 0 && (
              <TabsTrigger value="resources">Resources</TabsTrigger>
            )}
          </TabsList>

          {module.content?.theory && (
            <TabsContent value="lesson">
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="text-green-400 flex items-center gap-2">
                    <BookOpen className="w-5 h-5" />
                    Lesson Content
                  </CardTitle>
                </CardHeader>
                <CardContent className="prose prose-invert max-w-none">
                  <ReactMarkdown>{module.content.theory}</ReactMarkdown>
                </CardContent>
              </Card>
            </TabsContent>
          )}

          {module.content?.lab_guide && (
            <TabsContent value="lab">
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="text-green-400 flex items-center gap-2">
                    <TargetIcon className="w-5 h-5" />
                    Lab Guide
                  </CardTitle>
                </CardHeader>
                <CardContent className="prose prose-invert max-w-none">
                  <ReactMarkdown>{module.content.lab_guide}</ReactMarkdown>
                </CardContent>
              </Card>
            </TabsContent>
          )}

          {module.content?.hints && module.content.hints.length > 0 && (
            <TabsContent value="hints">
              <div className="space-y-4">
                {module.content.hints.map((hint, index) => (
                  <Card key={index} className="bg-gray-900/50 border-yellow-500/20">
                    <CardContent className="p-4">
                      {!revealedHints.includes(index) ? (
                        <Button
                          onClick={() => revealHint(index)}
                          variant="outline"
                          className="border-yellow-500/30 text-yellow-400 hover:bg-yellow-500/10"
                        >
                          <Lightbulb className="w-4 h-4 mr-2" />
                          Reveal Hint {index + 1}
                        </Button>
                      ) : (
                        <div>
                          <p className="text-sm text-yellow-400 mb-2 font-bold">Hint {index + 1}:</p>
                          <p className="text-gray-300">{hint.hint_text}</p>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                ))}
              </div>
            </TabsContent>
          )}

          {module.content?.video_url && (
            <TabsContent value="video">
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <CardTitle className="text-green-400 flex items-center gap-2">
                    <Video className="w-5 h-5" />
                    Video Tutorial
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="aspect-video bg-black rounded-lg overflow-hidden">
                    <iframe
                      src={module.content.video_url}
                      className="w-full h-full"
                      allowFullScreen
                    />
                  </div>
                </CardContent>
              </Card>
            </TabsContent>
          )}

          {module.content?.resources && module.content.resources.length > 0 && (
            <TabsContent value="resources">
              <div className="grid md:grid-cols-2 gap-4">
                {module.content.resources.map((resource, index) => (
                  <Card key={index} className="bg-gray-900/50 border-green-500/20">
                    <CardContent className="p-4">
                      <div className="flex justify-between items-start">
                        <div>
                          <p className="font-bold text-gray-200">{resource.title}</p>
                          <Badge variant="outline" className="mt-1 text-xs">
                            {resource.type}
                          </Badge>
                        </div>
                        <a 
                          href={resource.url} 
                          target="_blank" 
                          rel="noopener noreferrer"
                          className="text-green-400 hover:text-green-300"
                        >
                          <ExternalLink className="w-5 h-5" />
                        </a>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </TabsContent>
          )}
        </Tabs>

        {/* Flag Submission (if required) */}
        {module.completion_criteria?.requires_flag && progress && progress.status !== 'completed' && (
          <Card className="mt-6 bg-gray-900/50 border-green-500/20">
            <CardHeader>
              <CardTitle className="text-green-400 flex items-center gap-2">
                <Flag className="w-5 h-5" />
                Submit Flag
              </CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={(e) => { e.preventDefault(); submitFlagMutation.mutate(flag); }} className="flex gap-3">
                <Input
                  placeholder="flag{...}"
                  value={flag}
                  onChange={(e) => setFlag(e.target.value)}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                />
                <Button type="submit" className="bg-green-600 hover:bg-green-700">
                  Submit
                </Button>
              </form>
            </CardContent>
          </Card>
        )}

        {/* Walkthrough (hidden until viewed) */}
        {module.content?.walkthrough && progress && (
          <Card className="mt-6 bg-gray-900/50 border-purple-500/20">
            <CardHeader>
              <div className="flex justify-between items-center">
                <CardTitle className="text-purple-400">Solution Walkthrough</CardTitle>
                <Button
                  onClick={toggleWalkthrough}
                  variant="outline"
                  className="border-purple-500/30"
                >
                  {showWalkthrough ? (
                    <>
                      <EyeOff className="w-4 h-4 mr-2" />
                      Hide
                    </>
                  ) : (
                    <>
                      <Eye className="w-4 h-4 mr-2" />
                      Reveal
                    </>
                  )}
                </Button>
              </div>
            </CardHeader>
            {showWalkthrough && (
              <CardContent className="prose prose-invert max-w-none">
                <ReactMarkdown>{module.content.walkthrough}</ReactMarkdown>
              </CardContent>
            )}
          </Card>
        )}

        {/* Complete Button */}
        {progress && progress.status !== 'completed' && (
          <div className="mt-6 flex justify-end">
            <Button
              onClick={handleComplete}
              disabled={!canComplete()}
              className="bg-green-600 hover:bg-green-700"
              size="lg"
            >
              <Award className="w-5 h-5 mr-2" />
              Complete Module
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
