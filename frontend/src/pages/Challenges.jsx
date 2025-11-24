
import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Input } from "@/components/ui/input";
import { Search } from "lucide-react";
import ChallengeCard from "../components/challenges/ChallengeCard";
import ChallengeModal from "../components/challenges/ChallengeModal";
import { useUserStats } from "../components/hooks/useUserStats"; // Import the new hook with corrected path

export default function Challenges() {
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedChallenge, setSelectedChallenge] = useState(null);
  const [submitResult, setSubmitResult] = useState(null);
  const [user, setUser] = useState(null);
  const [userTeam, setUserTeam] = useState(null);
  
  const queryClient = useQueryClient();

  // Initialize userStats hook
  const userStats = useUserStats(user?.id);

  useEffect(() => {
    const loadUser = async () => {
      try {
        const currentUser = await base44.auth.me();
        setUser(currentUser);
        
        if (currentUser.team_id) {
          const team = await base44.entities.Team.filter({ id: currentUser.team_id });
          setUserTeam(team[0]);
        }
      } catch (error) {
        console.error("Error loading user:", error);
      }
    };
    loadUser();
  }, []);

  const { data: challenges = [], isLoading } = useQuery({
    queryKey: ['challenges'],
    queryFn: () => base44.entities.Challenge.list(),
  });

  const submitFlagMutation = useMutation({
    mutationFn: async ({ challengeId, flag }) => {
      const challenge = challenges.find(c => c.id === challengeId);
      const isCorrect = flag.trim() === challenge.flag.trim();
      
      const submission = await base44.entities.Submission.create({
        team_id: userTeam.id,
        challenge_id: challengeId,
        submitted_flag: flag,
        is_correct: isCorrect,
        points_earned: isCorrect ? challenge.points : 0
      });

      if (isCorrect) {
        const updatedChallengesSolved = [...(userTeam.challenges_solved || []), challengeId];
        await base44.entities.Team.update(userTeam.id, {
          total_points: (userTeam.total_points || 0) + challenge.points,
          challenges_solved: updatedChallengesSolved
        });
        
        await base44.entities.Challenge.update(challengeId, {
          solves: (challenge.solves || 0) + 1
        });

        // Update user stats
        if (user?.id) {
          userStats.updateCompetitionStats({
            action: 'challenge_solved',
            data: {
              points: challenge.points
            }
          });
          
          // Update skill matrix based on category
          const skillMapping = {
            'web': 'web_security',
            'crypto': 'cryptography',
            'forensics': 'forensics',
            'pwn': 'exploitation',
            'reverse': 'reverse_engineering',
            'misc': 'network_security'
          };
          
          const mappedSkill = skillMapping[challenge.category];
          if (mappedSkill) {
            const increment = challenge.difficulty === 'easy' ? 5 :
                            challenge.difficulty === 'medium' ? 10 :
                            challenge.difficulty === 'hard' ? 15 : 20;
            
            userStats.updateSkillMatrix({
              category: mappedSkill,
              increment
            });
          }
          
          // Award achievements
          const solvedCount = updatedChallengesSolved.length;
          
          if (solvedCount === 1) {
            userStats.awardAchievement({
              achievementId: 'first_blood',
              title: 'First Blood',
              description: 'Solved your first challenge'
            });
          } else if (solvedCount === 10) {
            userStats.awardAchievement({
              achievementId: 'flag_hunter',
              title: 'Flag Hunter',
              description: 'Solved 10 challenges'
            });
          } else if (solvedCount === 50) {
            userStats.awardAchievement({
              achievementId: 'elite_hacker',
              title: 'Elite Hacker',
              description: 'Solved 50 challenges'
            });
          }
        }

        // Award dollars if challenge has dollar_value
        if (challenge.dollar_value && challenge.dollar_value > 0) {
          const bankAccounts = await base44.entities.BankAccount.filter({ team_id: userTeam.id });
          if (bankAccounts.length > 0) {
            const account = bankAccounts[0];
            await base44.entities.BankAccount.update(account.id, {
              balance: account.balance + challenge.dollar_value,
              total_earned: (account.total_earned || 0) + challenge.dollar_value
            });

            await base44.entities.Transaction.create({
              to_team_id: userTeam.id,
              amount: challenge.dollar_value,
              transaction_type: 'challenge_reward',
              reference_id: challengeId,
              description: `Reward for solving: ${challenge.name}`,
              status: 'completed',
              metadata: {
                challenge_name: challenge.name,
                team_name: userTeam.name
              }
            });
          }
        }
      }

      return { isCorrect, points: challenge.points, dollars: challenge.dollar_value || 0 };
    },
    onSuccess: (data) => {
      queryClient.invalidateQueries(['challenges']);
      queryClient.invalidateQueries(['teams']);
      queryClient.invalidateQueries(['bank-account']);
      queryClient.invalidateQueries(['transactions']);
      queryClient.invalidateQueries(['user-stats', user?.id]); // Invalidate user stats query
      
      const dollarMessage = data.dollars > 0 ? ` and $${data.dollars}` : '';
      setSubmitResult({
        correct: data.isCorrect,
        message: data.isCorrect 
          ? `Correct! You earned ${data.points} points${dollarMessage}! 🎉` 
          : "Incorrect flag. Try again!"
      });
      
      if (data.isCorrect) {
        setTimeout(() => {
          setSelectedChallenge(null);
          setSubmitResult(null);
        }, 2000);
      }
    },
  });

  const filteredChallenges = challenges.filter(challenge => {
    const matchesCategory = selectedCategory === 'all' || challenge.category === selectedCategory;
    const matchesSearch = challenge.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
                         challenge.description.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesCategory && matchesSearch && challenge.is_active;
  });

  const categories = ['all', 'web', 'crypto', 'forensics', 'pwn', 'reverse', 'misc'];

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-cyan-500/20 to-blue-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 to-blue-400 mb-2">
            Challenges
          </h1>
          <p className="text-gray-400 text-lg">Select a challenge and capture the flag</p>
        </div>

        {!userTeam && (
          <div className="mb-6 p-4 bg-yellow-500/10 border border-yellow-500/30 rounded-lg">
            <p className="text-yellow-400">⚠️ You need to join a team before you can submit flags</p>
          </div>
        )}

        <div className="mb-6 flex flex-col md:flex-row gap-4">
          <div className="flex-1">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-500" />
              <Input
                placeholder="Search challenges..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-10 bg-gray-900/50 border-green-500/20 text-gray-200 placeholder:text-gray-500"
              />
            </div>
          </div>
          
          <Tabs value={selectedCategory} onValueChange={setSelectedCategory}>
            <TabsList className="bg-gray-900/50 border border-green-500/20">
              {categories.map(category => (
                <TabsTrigger 
                  key={category} 
                  value={category}
                  className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400"
                >
                  {category.charAt(0).toUpperCase() + category.slice(1)}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredChallenges.map((challenge, index) => (
            <ChallengeCard
              key={challenge.id}
              challenge={challenge}
              onClick={() => {
                setSelectedChallenge(challenge);
                setSubmitResult(null);
              }}
              isSolved={userTeam?.challenges_solved?.includes(challenge.id)}
              index={index}
            />
          ))}
        </div>

        {filteredChallenges.length === 0 && !isLoading && (
          <div className="text-center py-12">
            <p className="text-gray-500 text-lg">No challenges found</p>
          </div>
        )}

        <ChallengeModal
          challenge={selectedChallenge}
          isOpen={!!selectedChallenge}
          onClose={() => {
            setSelectedChallenge(null);
            setSubmitResult(null);
          }}
          onSubmit={(flag) => submitFlagMutation.mutate({ 
            challengeId: selectedChallenge.id, 
            flag 
          })}
          isSubmitting={submitFlagMutation.isPending}
          submitResult={submitResult}
          isSolved={userTeam?.challenges_solved?.includes(selectedChallenge?.id)}
        />
      </div>
    </div>
  );
}
