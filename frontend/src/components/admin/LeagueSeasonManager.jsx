import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Trophy, Calendar, Plus, Edit, Trash2 } from "lucide-react";
import { motion } from "framer-motion";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";

export default function LeagueSeasonManager({ 
  leagues,
  seasons,
  onCreateLeague,
  onUpdateLeague,
  onDeleteLeague,
  onCreateSeason,
  onUpdateSeason,
  onDeleteSeason,
  isProcessing
}) {
  const [showLeagueDialog, setShowLeagueDialog] = useState(false);
  const [showSeasonDialog, setShowSeasonDialog] = useState(false);
  const [editingLeague, setEditingLeague] = useState(null);
  const [editingSeason, setEditingSeason] = useState(null);
  
  const [leagueForm, setLeagueForm] = useState({
    name: '',
    description: '',
    category: 'open',
    eligibility_requirements: '',
    icon: '🏆',
    color: '#00ff41'
  });

  const [seasonForm, setSeasonForm] = useState({
    name: '',
    description: '',
    start_date: '',
    end_date: '',
    leagues: [],
    banner_image: ''
  });

  const leagueCategories = [
    { value: 'high_school', label: 'High School', icon: '🎓' },
    { value: 'two_year_college', label: '2-Year College', icon: '🏫' },
    { value: 'four_year_college', label: '4-Year College', icon: '🎓' },
    { value: 'post_graduate', label: 'Post Graduate', icon: '👨‍🎓' },
    { value: 'professional', label: 'Professional', icon: '💼' },
    { value: 'military', label: 'Military', icon: '⚔️' },
    { value: 'open', label: 'Open', icon: '🌍' }
  ];

  const handleLeagueSubmit = (e) => {
    e.preventDefault();
    if (editingLeague) {
      onUpdateLeague(editingLeague.id, leagueForm);
    } else {
      onCreateLeague(leagueForm);
    }
    setShowLeagueDialog(false);
    setEditingLeague(null);
    setLeagueForm({
      name: '',
      description: '',
      category: 'open',
      eligibility_requirements: '',
      icon: '🏆',
      color: '#00ff41'
    });
  };

  const handleSeasonSubmit = (e) => {
    e.preventDefault();
    if (editingSeason) {
      onUpdateSeason(editingSeason.id, seasonForm);
    } else {
      onCreateSeason(seasonForm);
    }
    setShowSeasonDialog(false);
    setEditingSeason(null);
    setSeasonForm({
      name: '',
      description: '',
      start_date: '',
      end_date: '',
      leagues: [],
      banner_image: ''
    });
  };

  const handleEditLeague = (league) => {
    setEditingLeague(league);
    setLeagueForm({
      name: league.name,
      description: league.description || '',
      category: league.category,
      eligibility_requirements: league.eligibility_requirements || '',
      icon: league.icon || '🏆',
      color: league.color || '#00ff41'
    });
    setShowLeagueDialog(true);
  };

  const handleEditSeason = (season) => {
    setEditingSeason(season);
    setSeasonForm({
      name: season.name,
      description: season.description || '',
      start_date: season.start_date,
      end_date: season.end_date,
      leagues: season.leagues || [],
      banner_image: season.banner_image || ''
    });
    setShowSeasonDialog(true);
  };

  return (
    <div className="space-y-6">
      {/* Leagues Section */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400 flex items-center gap-2">
              <Trophy className="w-5 h-5" />
              Leagues
            </CardTitle>
            <Button
              onClick={() => {
                setEditingLeague(null);
                setShowLeagueDialog(true);
              }}
              className="bg-green-600 hover:bg-green-700"
            >
              <Plus className="w-4 h-4 mr-2" />
              Create League
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {leagues?.length === 0 ? (
            <div className="text-center py-8">
              <Trophy className="w-12 h-12 mx-auto mb-4 text-gray-600" />
              <p className="text-gray-500">No leagues created yet</p>
            </div>
          ) : (
            <div className="grid md:grid-cols-2 gap-4">
              {leagues?.map((league, index) => (
                <motion.div
                  key={league.id}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: index * 0.05 }}
                  className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10 hover:border-green-500/20 transition-all"
                >
                  <div className="flex justify-between items-start mb-3">
                    <div className="flex items-center gap-3">
                      <span className="text-3xl">{league.icon}</span>
                      <div>
                        <h3 className="font-bold text-gray-200">{league.name}</h3>
                        <Badge className="mt-1 bg-purple-500/20 text-purple-400">
                          {leagueCategories.find(c => c.value === league.category)?.label}
                        </Badge>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => handleEditLeague(league)}
                        className="text-blue-400 hover:bg-blue-500/10"
                      >
                        <Edit className="w-4 h-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => onDeleteLeague(league.id)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                  {league.description && (
                    <p className="text-sm text-gray-400">{league.description}</p>
                  )}
                </motion.div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Seasons Section */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400 flex items-center gap-2">
              <Calendar className="w-5 h-5" />
              Seasons
            </CardTitle>
            <Button
              onClick={() => {
                setEditingSeason(null);
                setShowSeasonDialog(true);
              }}
              className="bg-cyan-600 hover:bg-cyan-700"
            >
              <Plus className="w-4 h-4 mr-2" />
              Create Season
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {seasons?.length === 0 ? (
            <div className="text-center py-8">
              <Calendar className="w-12 h-12 mx-auto mb-4 text-gray-600" />
              <p className="text-gray-500">No seasons created yet</p>
            </div>
          ) : (
            <div className="space-y-4">
              {seasons?.map((season, index) => (
                <motion.div
                  key={season.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                  className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10 hover:border-green-500/20 transition-all"
                >
                  <div className="flex justify-between items-start">
                    <div className="flex-1">
                      <div className="flex items-center gap-3 mb-2">
                        <h3 className="font-bold text-gray-200 text-lg">{season.name}</h3>
                        {season.is_active && (
                          <Badge className="bg-green-500/20 text-green-400">Active</Badge>
                        )}
                      </div>
                      {season.description && (
                        <p className="text-sm text-gray-400 mb-3">{season.description}</p>
                      )}
                      <div className="flex gap-4 text-sm text-gray-500">
                        <span>📅 {new Date(season.start_date).toLocaleDateString()} - {new Date(season.end_date).toLocaleDateString()}</span>
                        {season.leagues?.length > 0 && (
                          <span>🏆 {season.leagues.length} leagues</span>
                        )}
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => handleEditSeason(season)}
                        className="text-blue-400 hover:bg-blue-500/10"
                      >
                        <Edit className="w-4 h-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => onDeleteSeason(season.id)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                </motion.div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* League Dialog */}
      <Dialog open={showLeagueDialog} onOpenChange={setShowLeagueDialog}>
        <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200">
          <DialogHeader>
            <DialogTitle className="text-green-400">
              {editingLeague ? 'Edit' : 'Create'} League
            </DialogTitle>
          </DialogHeader>
          
          <form onSubmit={handleLeagueSubmit} className="space-y-4">
            <div>
              <Label htmlFor="league_name" className="text-gray-300">League Name *</Label>
              <Input
                id="league_name"
                value={leagueForm.name}
                onChange={(e) => setLeagueForm({...leagueForm, name: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="High School League"
                required
              />
            </div>

            <div>
              <Label htmlFor="league_category" className="text-gray-300">Category *</Label>
              <Select 
                value={leagueForm.category} 
                onValueChange={(v) => setLeagueForm({...leagueForm, category: v})}
              >
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20">
                  {leagueCategories.map(cat => (
                    <SelectItem key={cat.value} value={cat.value} className="text-gray-200">
                      {cat.icon} {cat.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="league_description" className="text-gray-300">Description</Label>
              <Textarea
                id="league_description"
                value={leagueForm.description}
                onChange={(e) => setLeagueForm({...leagueForm, description: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                placeholder="For students currently enrolled in high school..."
              />
            </div>

            <div>
              <Label htmlFor="league_eligibility" className="text-gray-300">Eligibility Requirements</Label>
              <Textarea
                id="league_eligibility"
                value={leagueForm.eligibility_requirements}
                onChange={(e) => setLeagueForm({...leagueForm, eligibility_requirements: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                placeholder="Must provide proof of current enrollment..."
              />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <Label htmlFor="league_icon" className="text-gray-300">Icon (Emoji)</Label>
                <Input
                  id="league_icon"
                  value={leagueForm.icon}
                  onChange={(e) => setLeagueForm({...leagueForm, icon: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  placeholder="🏆"
                />
              </div>

              <div>
                <Label htmlFor="league_color" className="text-gray-300">Theme Color</Label>
                <Input
                  id="league_color"
                  type="color"
                  value={leagueForm.color}
                  onChange={(e) => setLeagueForm({...leagueForm, color: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-10"
                />
              </div>
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setShowLeagueDialog(false)}
                className="border-gray-600"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-green-600 hover:bg-green-700"
                disabled={isProcessing}
              >
                {editingLeague ? 'Update' : 'Create'} League
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Season Dialog */}
      <Dialog open={showSeasonDialog} onOpenChange={setShowSeasonDialog}>
        <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200 max-w-2xl">
          <DialogHeader>
            <DialogTitle className="text-green-400">
              {editingSeason ? 'Edit' : 'Create'} Season
            </DialogTitle>
          </DialogHeader>
          
          <form onSubmit={handleSeasonSubmit} className="space-y-4">
            <div>
              <Label htmlFor="season_name" className="text-gray-300">Season Name *</Label>
              <Input
                id="season_name"
                value={seasonForm.name}
                onChange={(e) => setSeasonForm({...seasonForm, name: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="Fall 2024"
                required
              />
            </div>

            <div>
              <Label htmlFor="season_description" className="text-gray-300">Description</Label>
              <Textarea
                id="season_description"
                value={seasonForm.description}
                onChange={(e) => setSeasonForm({...seasonForm, description: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                placeholder="Fall competition season with multiple events..."
              />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <Label htmlFor="season_start" className="text-gray-300">Start Date *</Label>
                <Input
                  id="season_start"
                  type="date"
                  value={seasonForm.start_date}
                  onChange={(e) => setSeasonForm({...seasonForm, start_date: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  required
                />
              </div>

              <div>
                <Label htmlFor="season_end" className="text-gray-300">End Date *</Label>
                <Input
                  id="season_end"
                  type="date"
                  value={seasonForm.end_date}
                  onChange={(e) => setSeasonForm({...seasonForm, end_date: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  required
                />
              </div>
            </div>

            <div>
              <Label htmlFor="season_banner" className="text-gray-300">Banner Image URL</Label>
              <Input
                id="season_banner"
                value={seasonForm.banner_image}
                onChange={(e) => setSeasonForm({...seasonForm, banner_image: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="https://example.com/banner.jpg"
              />
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setShowSeasonDialog(false)}
                className="border-gray-600"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-green-600 hover:bg-green-700"
                disabled={isProcessing}
              >
                {editingSeason ? 'Update' : 'Create'} Season
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}