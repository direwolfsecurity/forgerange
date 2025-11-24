import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BookOpen, Clock, CheckCircle2, Circle, Lock, Play, Trophy, Award } from "lucide-react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { createPageUrl } from "@/utils";

export default function CourseDetail() {
  const [user, setUser] = useState(null);
  const urlParams = new URLSearchParams(window.location.search);
  const courseId = urlParams.get('id');
  const queryClient = useQueryClient();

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

  const { data: course } = useQuery({
    queryKey: ['course', courseId],
    queryFn: async () => {
      const courses = await base44.entities.Course.filter({ id: courseId });
      return courses[0];
    },
    enabled: !!courseId
  });

  const { data: modules = [] } = useQuery({
    queryKey: ['course-modules', courseId],
    queryFn: async () => {
      if (!course?.modules) return [];
      const modulePromises = course.modules.map(moduleId =>
        base44.entities.LearningModule.filter({ id: moduleId })
      );
      const modulesArrays = await Promise.all(modulePromises);
      return modulesArrays.map(arr => arr[0]).filter(Boolean);
    },
    enabled: !!course?.modules
  });

  const { data: courseProgress } = useQuery({
    queryKey: ['course-progress', courseId, user?.id],
    queryFn: async () => {
      if (!user?.id || !courseId) return null;
      const progress = await base44.entities.PlayerProgress.filter({
        user_id: user.id,
        entity_id: courseId,
        entity_type: 'course'
      });
      return progress[0] || null;
    },
    enabled: !!user?.id && !!courseId
  });

  const { data: moduleProgresses = [] } = useQuery({
    queryKey: ['module-progresses', user?.id, courseId],
    queryFn: async () => {
      if (!user?.id || !modules.length) return [];
      const progressPromises = modules.map(module =>
        base44.entities.PlayerProgress.filter({
          user_id: user.id,
          entity_id: module.id,
          entity_type: 'learning_module',
          context: 'learning'
        })
      );
      const progressArrays = await Promise.all(progressPromises);
      return progressArrays.map(arr => arr[0]).filter(Boolean);
    },
    enabled: !!user?.id && modules.length > 0
  });

  const startCourseMutation = useMutation({
    mutationFn: async () => {
      return await base44.entities.PlayerProgress.create({
        user_id: user.id,
        entity_id: courseId,
        entity_type: 'course',
        context: 'learning',
        status: 'in_progress',
        started_at: new Date().toISOString()
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['course-progress']);
    }
  });

  const getModuleProgress = (moduleId) => {
    return moduleProgresses.find(p => p.entity_id === moduleId);
  };

  const isModuleLocked = (moduleIndex) => {
    if (moduleIndex === 0) return false;
    const previousModule = modules[moduleIndex - 1];
    const previousProgress = getModuleProgress(previousModule.id);
    return !previousProgress || previousProgress.status !== 'completed';
  };

  const completedModules = moduleProgresses.filter(p => p.status === 'completed').length;
  const totalModules = modules.length;
  const courseCompletionPercentage = totalModules > 0 ? Math.round((completedModules / totalModules) * 100) : 0;

  const difficultyColors = {
    beginner: "bg-green-500/20 text-green-400",
    intermediate: "bg-yellow-500/20 text-yellow-400",
    advanced: "bg-orange-500/20 text-orange-400",
    expert: "bg-red-500/20 text-red-400"
  };

  const statusIcons = {
    completed: <CheckCircle2 className="w-5 h-5 text-green-400" />,
    in_progress: <Circle className="w-5 h-5 text-blue-400 animate-pulse" />,
    not_started: <Circle className="w-5 h-5 text-gray-600" />,
  };

  if (!course) {
    return (
      <div className="min-h-screen p-6 md:p-8 flex items-center justify-center">
        <p className="text-gray-500">Loading course...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-6xl mx-auto">
        {/* Course Header */}
        <div className="mb-8">
          <Link to={createPageUrl("Learn")}>
            <Button variant="outline" className="mb-4 border-gray-600">
              ← Back to Courses
            </Button>
          </Link>
          
          <div className="relative">
            <div className="absolute inset-0 bg-gradient-to-r from-blue-500/20 to-purple-500/20 blur-3xl -z-10"></div>
            {course.thumbnail_url && (
              <div className="h-64 overflow-hidden rounded-lg mb-6">
                <img 
                  src={course.thumbnail_url} 
                  alt={course.title}
                  className="w-full h-full object-cover"
                />
              </div>
            )}
            
            <div className="flex justify-between items-start mb-4">
              <div className="flex-1">
                <h1 className="text-4xl font-bold text-gray-200 mb-2">{course.title}</h1>
                <p className="text-gray-400 text-lg mb-4">{course.description}</p>
                
                <div className="flex flex-wrap gap-3">
                  <Badge className={difficultyColors[course.difficulty_level]}>
                    {course.difficulty_level}
                  </Badge>
                  <Badge variant="outline" className="flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {course.estimated_hours}h
                  </Badge>
                  <Badge variant="outline" className="flex items-center gap-1">
                    <BookOpen className="w-3 h-3" />
                    {totalModules} modules
                  </Badge>
                </div>
              </div>

              {!courseProgress ? (
                <Button 
                  onClick={() => startCourseMutation.mutate()}
                  className="bg-green-600 hover:bg-green-700 ml-4"
                  size="lg"
                >
                  <Play className="w-5 h-5 mr-2" />
                  Start Course
                </Button>
              ) : courseProgress.status === 'completed' ? (
                <div className="flex items-center gap-2 text-green-400 ml-4">
                  <Trophy className="w-8 h-8" />
                  <span className="text-lg font-bold">Completed!</span>
                </div>
              ) : null}
            </div>

            {courseProgress && courseProgress.status !== 'completed' && (
              <Card className="bg-gray-900/50 border-green-500/20 mb-6">
                <CardContent className="p-4">
                  <div className="flex justify-between items-center mb-2">
                    <span className="text-sm text-gray-400">Course Progress</span>
                    <span className="text-sm font-bold text-green-400">{courseCompletionPercentage}%</span>
                  </div>
                  <Progress value={courseCompletionPercentage} className="h-2" />
                  <p className="text-xs text-gray-500 mt-2">
                    {completedModules} of {totalModules} modules completed
                  </p>
                </CardContent>
              </Card>
            )}
          </div>
        </div>

        <Tabs defaultValue="modules" className="space-y-6">
          <TabsList className="bg-gray-900/50 border border-green-500/20">
            <TabsTrigger value="modules">Modules</TabsTrigger>
            <TabsTrigger value="about">About</TabsTrigger>
          </TabsList>

          <TabsContent value="modules" className="space-y-4">
            {modules.map((module, index) => {
              const progress = getModuleProgress(module.id);
              const isLocked = isModuleLocked(index);
              const status = progress?.status || 'not_started';

              return (
                <motion.div
                  key={module.id}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <Card className={`bg-gray-900/50 ${isLocked ? 'border-gray-700/20 opacity-60' : 'border-green-500/20 hover:border-green-500/40'} transition-all`}>
                    <CardContent className="p-6">
                      <div className="flex items-start gap-4">
                        <div className="flex-shrink-0 w-12 h-12 bg-gray-800 rounded-lg flex items-center justify-center">
                          {isLocked ? (
                            <Lock className="w-6 h-6 text-gray-600" />
                          ) : (
                            <span className="text-xl font-bold text-green-400">{index + 1}</span>
                          )}
                        </div>

                        <div className="flex-1">
                          <div className="flex justify-between items-start mb-2">
                            <div>
                              <h3 className="text-xl font-bold text-gray-200 mb-1">{module.title}</h3>
                              <p className="text-sm text-gray-400">{module.description}</p>
                            </div>
                            {statusIcons[status]}
                          </div>

                          <div className="flex flex-wrap gap-2 mb-3">
                            <Badge className="bg-blue-500/20 text-blue-400">
                              {module.module_type}
                            </Badge>
                            <Badge className={difficultyColors[module.difficulty]}>
                              {module.difficulty}
                            </Badge>
                            {module.estimated_minutes && (
                              <Badge variant="outline">
                                {module.estimated_minutes} min
                              </Badge>
                            )}
                          </div>

                          {progress && progress.status === 'in_progress' && (
                            <div className="mb-3">
                              <Progress value={progress.completion_percentage || 0} className="h-1.5" />
                            </div>
                          )}

                          <div className="flex justify-between items-center">
                            <div className="text-xs text-gray-500">
                              {progress?.time_spent_minutes ? `${progress.time_spent_minutes} min spent` : ''}
                            </div>
                            <Link to={createPageUrl(`LearningModule?id=${module.id}`)}>
                              <Button 
                                disabled={isLocked}
                                className={isLocked ? '' : 'bg-green-600 hover:bg-green-700'}
                              >
                                {status === 'completed' ? 'Review' : status === 'in_progress' ? 'Continue' : 'Start'}
                              </Button>
                            </Link>
                          </div>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}
          </TabsContent>

          <TabsContent value="about">
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardHeader>
                <CardTitle className="text-green-400">Learning Objectives</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  {course.learning_objectives?.map((objective, index) => (
                    <li key={index} className="flex items-start gap-2 text-gray-300">
                      <CheckCircle2 className="w-5 h-5 text-green-400 flex-shrink-0 mt-0.5" />
                      <span>{objective}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>

            {course.prerequisites && course.prerequisites.length > 0 && (
              <Card className="bg-gray-900/50 border-yellow-500/20 mt-6">
                <CardHeader>
                  <CardTitle className="text-yellow-400">Prerequisites</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-gray-400">Complete these courses before starting this one.</p>
                </CardContent>
              </Card>
            )}
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
