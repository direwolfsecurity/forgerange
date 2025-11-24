import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Input } from "@/components/ui/input";
import { 
  Network, 
  Trophy, 
  Clock, 
  DollarSign,
  Play,
  Search,
  CheckCircle2,
  Lock,
  Zap
} from "lucide-react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { createPageUrl } from "@/utils";
import PuzzleChainProgress from "../components/challenges/PuzzleChainProgress";
import { useToast } from "@/components/ui/use-toast";

export default function PuzzleChains() {
  const [user, setUser] = useState(null);
  const [userTeam, setUserTeam] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedChain, setSelectedChain] = useState(null);
  
  const queryClient = useQueryClient();
  const { toast } = useToast();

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

  const { data: chains = [] } = useQuery({
    queryKey: ['puzzle-chains'],
    queryFn: async () => {
      const allChains = await base44.entities.PuzzleChain.filter({ is_active: true });
      return allChains;
    },
  });

  const { data: progresses = [] } = useQuery({
    queryKey: ['puzzle-chain-progresses', userTeam?.id, user?.id],
    queryFn: async () => {
      if (!userTeam?.id && !user?.id) return [];
      
      const filter = userTeam?.id 
        ? { team_id: userTeam.id } 
        : { user_id: user.id };
      
      return await base44.entities.PuzzleChainProgress.filter(filter);
    },
    enabled: !!userTeam?.id || !!user?.id,
  });

  const startChainMutation = useMutation({
    mutationFn: async (chainId) => {
      const data = {
        chain_id: chainId,
        started_at: new Date().toISOString(),
        current_step: 0,
        completed_items: [],
        total_time_minutes: 0,
        is_completed: false
      };
      
      if (userTeam?.id) {
        data.team_id = userTeam.id;
      } else {
        data.user_id = user.id;
      }
      
      return await base44.entities.PuzzleChainProgress.create(data);
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['puzzle-chain-progresses']);
      toast({
        title: "Puzzle Chain Started!",
        description: "Good luck! Complete the challenges in order.",
      });
    },
  });

  const getProgress = (chainId) => {
    return progresses.find(p => p.chain_id === chainId);
  };

  const difficultyColors = {
    easy: "bg-green-500/20 text-green-400",
    medium: "bg-yellow-500/20 text-yellow-400",
    hard: "bg-orange-500/20 text-orange-400",
    insane: "bg-red-500/20 text-red-400"
  };

  const categoryColors = {
    web: "bg-blue-500/20 text-blue-400",
    crypto: "bg-purple-500/20 text-purple-400",
    forensics: "bg-green-500/20 text-green-400",
    pwn: "bg-red-500/20 text-red-400",
    reverse: "bg-yellow-500/20 text-yellow-400",
    network: "bg-cyan-500/20 text-cyan-400",
    mixed: "bg-pink-500/20 text-pink-400"
  };

  const categories = ['all', 'web', 'crypto', 'forensics', 'pwn', 'reverse', 'network', 'mixed'];

  const filteredChains = chains.filter(chain => {
    const matchesSearch = chain.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
                         chain.description?.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesCategory = selectedCategory === 'all' || chain.category === selectedCategory;
    return matchesSearch && matchesCategory;
  });

  if (selectedChain) {
    return (
      <div className="min-h-screen p-6 md:p-8">
        <div className="max-w-6xl mx-auto">
          <Button 
            variant="outline" 
            className="mb-4 border-gray-600"
            onClick={() => setSelectedChain(null)}
          >
            ← Back to Puzzle Chains
          </Button>
          
          <PuzzleChainProgress 
            chain={selectedChain}
            teamId={userTeam?.id}
            userId={user?.id}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8 relative">
          <div className="absolute inset-0 bg-gradient-to-r from-purple-500/20 to-pink-500/20 blur-3xl -z-10"></div>
          <h1 className="text-4xl md:text-5xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-purple-400 to-pink-400 mb-2">
            Puzzle Chains
          </h1>
          <p className="text-gray-400 text-lg">Complete linked challenges in sequence for bonus rewards</p>
        </div>

        {/* Filters */}
        <div className="mb-6 flex flex-col md:flex-row gap-4">
          <div className="flex-1">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-500" />
              <Input
                placeholder="Search puzzle chains..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-10 bg-gray-900/50 border-green-500/20 text-gray-200"
              />
            </div>
          </div>
          
          <Tabs value={selectedCategory} onValueChange={setSelectedCategory} className="w-full md:w-auto">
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

        {/* Chains Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredChains.map((chain, index) => {
            const progress = getProgress(chain.id);
            const completionPercentage = progress
              ? Math.round((progress.completed_items?.length || 0) / (chain.chain_items?.length || 1) * 100)
              : 0;

            return (
              <motion.div
                key={chain.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.05 }}
              >
                <Card className="bg-gray-900/50 border-green-500/20 hover:border-green-500/40 transition-all duration-300 h-full flex flex-col">
                  <CardHeader className="border-b border-green-500/10">
                    <div className="flex items-start justify-between mb-2">
                      <span className="text-4xl">{chain.icon}</span>
                      {progress?.is_completed && (
                        <Badge className="bg-green-500/20 text-green-400">
                          <CheckCircle2 className="w-3 h-3 mr-1" />
                          Completed
                        </Badge>
                      )}
                    </div>
                    <CardTitle className="text-lg text-gray-200">{chain.name}</CardTitle>
                    <div className="flex flex-wrap gap-2 mt-2">
                      <Badge className={difficultyColors[chain.difficulty]}>
                        {chain.difficulty}
                      </Badge>
                      <Badge className={categoryColors[chain.category]}>
                        {chain.category}
                      </Badge>
                      {chain.requires_sequential && (
                        <Badge variant="outline" className="text-xs">
                          <Lock className="w-3 h-3 mr-1" />
                          Sequential
                        </Badge>
                      )}
                    </div>
                  </CardHeader>
                  
                  <CardContent className="p-4 flex-1 flex flex-col">
                    <p className="text-sm text-gray-400 mb-4 line-clamp-3 flex-1">
                      {chain.description}
                    </p>

                    <div className="space-y-3 mt-auto">
                      {progress && !progress.is_completed && (
                        <div>
                          <div className="flex justify-between text-xs text-gray-500 mb-1">
                            <span>Progress</span>
                            <span>{completionPercentage}%</span>
                          </div>
                          <div className="w-full bg-gray-800 rounded-full h-2">
                            <div 
                              className="bg-green-500 h-2 rounded-full transition-all duration-300"
                              style={{ width: `${completionPercentage}%` }}
                            />
                          </div>
                        </div>
                      )}

                      <div className="flex flex-wrap gap-2 text-sm text-gray-500">
                        <div className="flex items-center gap-1">
                          <Network className="w-4 h-4" />
                          <span>{chain.chain_items?.length || 0} steps</span>
                        </div>
                        <div className="flex items-center gap-1">
                          <Trophy className="w-4 h-4" />
                          <span>{chain.total_points} pts</span>
                        </div>
                        {chain.bonus_points > 0 && (
                          <div className="flex items-center gap-1 text-yellow-400">
                            <Zap className="w-4 h-4" />
                            <span>+{chain.bonus_points}</span>
                          </div>
                        )}
                        {chain.total_dollar_value > 0 && (
                          <div className="flex items-center gap-1 text-green-400">
                            <DollarSign className="w-4 h-4" />
                            <span>${chain.total_dollar_value}</span>
                          </div>
                        )}
                        {chain.time_limit_minutes > 0 && (
                          <div className="flex items-center gap-1">
                            <Clock className="w-4 h-4" />
                            <span>{chain.time_limit_minutes} min</span>
                          </div>
                        )}
                      </div>

                      {progress?.is_completed ? (
                        <Button 
                          onClick={() => setSelectedChain(chain)}
                          variant="outline"
                          className="w-full border-green-500/30"
                        >
                          View Results
                        </Button>
                      ) : progress ? (
                        <Button 
                          onClick={() => setSelectedChain(chain)}
                          className="w-full bg-blue-600 hover:bg-blue-700"
                        >
                          Continue Chain
                        </Button>
                      ) : (
                        <Button 
                          onClick={() => {
                            startChainMutation.mutate(chain.id);
                            setSelectedChain(chain);
                          }}
                          className="w-full bg-green-600 hover:bg-green-700"
                        >
                          <Play className="w-4 h-4 mr-2" />
                          Start Chain
                        </Button>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </motion.div>
            );
          })}
        </div>

        {filteredChains.length === 0 && (
          <div className="text-center py-12">
            <Network className="w-16 h-16 mx-auto mb-4 text-gray-600 opacity-50" />
            <p className="text-gray-500 text-lg">No puzzle chains found</p>
          </div>
        )}
      </div>
    </div>
  );
}
