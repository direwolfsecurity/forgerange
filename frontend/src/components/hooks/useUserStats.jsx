import { useMutation, useQueryClient } from "@tanstack/react-query";
// import { base44 } from "@/api/base44Client";

export function useUserStats(userId) {
  const queryClient = useQueryClient();

  // Get or create user stats
  const getOrCreateStats = async (userId) => {
    let stats = await base44.entities.UserStats.filter({ user_id: userId });
    
    if (stats.length === 0) {
      // Create initial stats
      stats = [await base44.entities.UserStats.create({
        user_id: userId,
        learning_stats: {
          total_hours: 0,
          courses_completed: 0,
          modules_completed: 0,
          certificates_earned: 0,
          current_learning_streak_days: 0,
          longest_learning_streak_days: 0
        },
        practice_stats: {
          total_hours: 0,
          boxes_completed: 0,
          total_sessions: 0,
          average_session_minutes: 0,
          flags_captured: 0,
          success_rate: 0
        },
        competition_stats: {
          total_hours: 0,
          events_participated: 0,
          challenges_solved: 0,
          total_points: 0,
          best_rank: null,
          average_rank: null
        },
        skill_matrix: {
          web_security: 0,
          cryptography: 0,
          forensics: 0,
          exploitation: 0,
          reverse_engineering: 0,
          network_security: 0,
          cloud_security: 0,
          mobile_security: 0
        },
        achievements: [],
        last_activity: new Date().toISOString()
      })];
    }
    
    return stats[0];
  };

  // Update learning stats
  const updateLearningStatsMutation = useMutation({
    mutationFn: async ({ action, data }) => {
      const stats = await getOrCreateStats(userId);
      const learningStats = { ...stats.learning_stats };
      
      switch (action) {
        case 'module_completed':
          learningStats.modules_completed = (learningStats.modules_completed || 0) + 1;
          if (data.timeSpent) {
            learningStats.total_hours = (learningStats.total_hours || 0) + (data.timeSpent / 60);
          }
          break;
          
        case 'course_completed':
          learningStats.courses_completed = (learningStats.courses_completed || 0) + 1;
          if (data.earnedCertificate) {
            learningStats.certificates_earned = (learningStats.certificates_earned || 0) + 1;
          }
          break;
          
        case 'daily_activity':
          // Update learning streak
          const lastActivity = new Date(stats.last_activity);
          const today = new Date();
          const daysDiff = Math.floor((today - lastActivity) / (1000 * 60 * 60 * 24));
          
          if (daysDiff === 1) {
            // Consecutive day
            learningStats.current_learning_streak_days = (learningStats.current_learning_streak_days || 0) + 1;
            if (learningStats.current_learning_streak_days > (learningStats.longest_learning_streak_days || 0)) {
              learningStats.longest_learning_streak_days = learningStats.current_learning_streak_days;
            }
          } else if (daysDiff > 1) {
            // Streak broken
            learningStats.current_learning_streak_days = 1;
          }
          break;
      }
      
      return await base44.entities.UserStats.update(stats.id, {
        learning_stats: learningStats,
        last_activity: new Date().toISOString()
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['user-stats']);
    }
  });

  // Update practice stats
  const updatePracticeStatsMutation = useMutation({
    mutationFn: async ({ action, data }) => {
      const stats = await getOrCreateStats(userId);
      const practiceStats = { ...stats.practice_stats };
      
      switch (action) {
        case 'session_completed':
          practiceStats.total_sessions = (practiceStats.total_sessions || 0) + 1;
          if (data.duration) {
            practiceStats.total_hours = (practiceStats.total_hours || 0) + (data.duration / 60);
            
            // Calculate average session time
            const totalMinutes = practiceStats.total_hours * 60;
            practiceStats.average_session_minutes = totalMinutes / practiceStats.total_sessions;
          }
          if (data.flagsCaptured) {
            practiceStats.flags_captured = (practiceStats.flags_captured || 0) + data.flagsCaptured;
          }
          break;
          
        case 'box_completed':
          practiceStats.boxes_completed = (practiceStats.boxes_completed || 0) + 1;
          
          // Recalculate success rate
          if (practiceStats.total_sessions > 0) {
            practiceStats.success_rate = (practiceStats.boxes_completed / practiceStats.total_sessions) * 100;
          }
          break;
      }
      
      return await base44.entities.UserStats.update(stats.id, {
        practice_stats: practiceStats,
        last_activity: new Date().toISOString()
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['user-stats']);
    }
  });

  // Update competition stats
  const updateCompetitionStatsMutation = useMutation({
    mutationFn: async ({ action, data }) => {
      const stats = await getOrCreateStats(userId);
      const competitionStats = { ...stats.competition_stats };
      
      switch (action) {
        case 'challenge_solved':
          competitionStats.challenges_solved = (competitionStats.challenges_solved || 0) + 1;
          if (data.points) {
            competitionStats.total_points = (competitionStats.total_points || 0) + data.points;
          }
          break;
          
        case 'event_joined':
          competitionStats.events_participated = (competitionStats.events_participated || 0) + 1;
          break;
          
        case 'ranking_updated':
          if (data.rank) {
            if (!competitionStats.best_rank || data.rank < competitionStats.best_rank) {
              competitionStats.best_rank = data.rank;
            }
            
            // Calculate average rank
            const prevTotal = (competitionStats.average_rank || 0) * (competitionStats.events_participated || 1);
            competitionStats.average_rank = (prevTotal + data.rank) / competitionStats.events_participated;
          }
          break;
      }
      
      return await base44.entities.UserStats.update(stats.id, {
        competition_stats: competitionStats,
        last_activity: new Date().toISOString()
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['user-stats']);
    }
  });

  // Update skill matrix
  const updateSkillMatrixMutation = useMutation({
    mutationFn: async ({ category, increment }) => {
      const stats = await getOrCreateStats(userId);
      const skillMatrix = { ...stats.skill_matrix };
      
      if (skillMatrix[category] !== undefined) {
        skillMatrix[category] = Math.min(100, (skillMatrix[category] || 0) + increment);
      }
      
      return await base44.entities.UserStats.update(stats.id, {
        skill_matrix: skillMatrix,
        last_activity: new Date().toISOString()
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['user-stats']);
    }
  });

  // Award achievement
  const awardAchievementMutation = useMutation({
    mutationFn: async ({ achievementId, title, description }) => {
      const stats = await getOrCreateStats(userId);
      const achievements = [...(stats.achievements || [])];
      
      // Check if already earned
      if (achievements.some(a => a.achievement_id === achievementId)) {
        return stats;
      }
      
      achievements.push({
        achievement_id: achievementId,
        earned_date: new Date().toISOString(),
        title,
        description
      });
      
      return await base44.entities.UserStats.update(stats.id, {
        achievements,
        last_activity: new Date().toISOString()
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['user-stats']);
    }
  });

  return {
    updateLearningStats: updateLearningStatsMutation.mutate,
    updatePracticeStats: updatePracticeStatsMutation.mutate,
    updateCompetitionStats: updateCompetitionStatsMutation.mutate,
    updateSkillMatrix: updateSkillMatrixMutation.mutate,
    awardAchievement: awardAchievementMutation.mutate,
  };
}
