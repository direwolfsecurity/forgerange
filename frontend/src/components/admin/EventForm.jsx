import React, { useState } from 'react';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Calendar, MapPin, Users, Trophy, Plus, Trash2, Save, X, Image as ImageIcon } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { Alert, AlertDescription } from "@/components/ui/alert";

export default function EventForm({ 
  onSubmit, 
  onCancel, 
  editingEvent, 
  isProcessing,
  seasons,
  leagues,
  challenges 
}) {
  const [formData, setFormData] = useState(editingEvent || {
    name: '',
    description: '',
    season_id: '',
    start_date: '',
    end_date: '',
    location_type: 'online',
    location_address: '',
    location_details: '',
    competition_type: 'teams',
    max_team_size: 5,
    registration_open: true,
    registration_start: '',
    registration_end: '',
    max_participants: null,
    scoreboard_visibility: 'public',
    participating_leagues: [],
    sponsors: [],
    challenges: [],
    is_active: false,
    banner_image: '',
    rules: '',
    prizes: []
  });

  const [newSponsor, setNewSponsor] = useState({
    name: '',
    logo_url: '',
    website: '',
    tier: 'bronze'
  });

  const [newPrize, setNewPrize] = useState({
    place: 1,
    description: '',
    value: ''
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit(formData);
  };

  const addSponsor = () => {
    if (newSponsor.name) {
      setFormData({
        ...formData,
        sponsors: [...formData.sponsors, { ...newSponsor }]
      });
      setNewSponsor({
        name: '',
        logo_url: '',
        website: '',
        tier: 'bronze'
      });
    }
  };

  const removeSponsor = (index) => {
    setFormData({
      ...formData,
      sponsors: formData.sponsors.filter((_, i) => i !== index)
    });
  };

  const addPrize = () => {
    if (newPrize.description) {
      setFormData({
        ...formData,
        prizes: [...formData.prizes, { ...newPrize }]
      });
      setNewPrize({
        place: formData.prizes.length + 2,
        description: '',
        value: ''
      });
    }
  };

  const removePrize = (index) => {
    setFormData({
      ...formData,
      prizes: formData.prizes.filter((_, i) => i !== index)
    });
  };

  const toggleLeague = (leagueId) => {
    const leagues = formData.participating_leagues.includes(leagueId)
      ? formData.participating_leagues.filter(id => id !== leagueId)
      : [...formData.participating_leagues, leagueId];
    setFormData({ ...formData, participating_leagues: leagues });
  };

  const toggleChallenge = (challengeId) => {
    const eventChallenges = formData.challenges.includes(challengeId)
      ? formData.challenges.filter(id => id !== challengeId)
      : [...formData.challenges, challengeId];
    setFormData({ ...formData, challenges: eventChallenges });
  };

  const sponsorTierColors = {
    platinum: 'bg-gradient-to-r from-slate-300 to-slate-100 text-slate-900',
    gold: 'bg-gradient-to-r from-yellow-400 to-yellow-300 text-yellow-900',
    silver: 'bg-gradient-to-r from-gray-300 to-gray-200 text-gray-900',
    bronze: 'bg-gradient-to-r from-orange-400 to-orange-300 text-orange-900'
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="text-green-400 flex items-center gap-2">
          <Trophy className="w-5 h-5" />
          {editingEvent ? 'Edit' : 'Create'} Event
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        <form onSubmit={handleSubmit} className="space-y-6">
          <Tabs defaultValue="basic" className="w-full">
            <TabsList className="grid w-full grid-cols-5 bg-gray-800 border border-green-500/20">
              <TabsTrigger value="basic" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Basic Info
              </TabsTrigger>
              <TabsTrigger value="location" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Location
              </TabsTrigger>
              <TabsTrigger value="registration" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Registration
              </TabsTrigger>
              <TabsTrigger value="leagues" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Leagues
              </TabsTrigger>
              <TabsTrigger value="details" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Details
              </TabsTrigger>
            </TabsList>

            {/* Basic Info Tab */}
            <TabsContent value="basic" className="space-y-4 mt-4">
              <div>
                <Label htmlFor="name" className="text-gray-300">Event Name *</Label>
                <Input
                  id="name"
                  value={formData.name}
                  onChange={(e) => setFormData({...formData, name: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  placeholder="Spring 2025 CTF Championship"
                  required
                />
              </div>

              <div>
                <Label htmlFor="description" className="text-gray-300">Description</Label>
                <Textarea
                  id="description"
                  value={formData.description}
                  onChange={(e) => setFormData({...formData, description: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-24"
                  placeholder="Join us for an exciting cybersecurity competition..."
                />
              </div>

              <div>
                <Label htmlFor="season" className="text-gray-300">Season</Label>
                <Select 
                  value={formData.season_id} 
                  onValueChange={(v) => setFormData({...formData, season_id: v})}
                >
                  <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue placeholder="Select season (optional)" />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-800 border-green-500/20">
                    <SelectItem value={null} className="text-gray-200">No season</SelectItem>
                    {seasons?.map(season => (
                      <SelectItem key={season.id} value={season.id} className="text-gray-200">
                        {season.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="start_date" className="text-gray-300">Start Date & Time *</Label>
                  <Input
                    id="start_date"
                    type="datetime-local"
                    value={formData.start_date}
                    onChange={(e) => setFormData({...formData, start_date: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    required
                  />
                </div>

                <div>
                  <Label htmlFor="end_date" className="text-gray-300">End Date & Time *</Label>
                  <Input
                    id="end_date"
                    type="datetime-local"
                    value={formData.end_date}
                    onChange={(e) => setFormData({...formData, end_date: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    required
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="banner_image" className="text-gray-300">Banner Image URL</Label>
                <Input
                  id="banner_image"
                  value={formData.banner_image}
                  onChange={(e) => setFormData({...formData, banner_image: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  placeholder="https://example.com/banner.jpg"
                />
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="competition_type" className="text-gray-300">Competition Type</Label>
                  <Select 
                    value={formData.competition_type} 
                    onValueChange={(v) => setFormData({...formData, competition_type: v})}
                  >
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20">
                      <SelectItem value="teams" className="text-gray-200">Teams</SelectItem>
                      <SelectItem value="individuals" className="text-gray-200">Individuals</SelectItem>
                      <SelectItem value="both" className="text-gray-200">Both</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                {formData.competition_type !== 'individuals' && (
                  <div>
                    <Label htmlFor="max_team_size" className="text-gray-300">Max Team Size</Label>
                    <Input
                      id="max_team_size"
                      type="number"
                      value={formData.max_team_size}
                      onChange={(e) => setFormData({...formData, max_team_size: parseInt(e.target.value)})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      min="1"
                    />
                  </div>
                )}
              </div>

              <div>
                <Label htmlFor="scoreboard_visibility" className="text-gray-300">Scoreboard Visibility</Label>
                <Select 
                  value={formData.scoreboard_visibility} 
                  onValueChange={(v) => setFormData({...formData, scoreboard_visibility: v})}
                >
                  <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-800 border-green-500/20">
                    <SelectItem value="public" className="text-gray-200">Public</SelectItem>
                    <SelectItem value="participants_only" className="text-gray-200">Participants Only</SelectItem>
                    <SelectItem value="private" className="text-gray-200">Private (Admin Only)</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </TabsContent>

            {/* Location Tab */}
            <TabsContent value="location" className="space-y-4 mt-4">
              <div>
                <Label htmlFor="location_type" className="text-gray-300">Location Type</Label>
                <Select 
                  value={formData.location_type} 
                  onValueChange={(v) => setFormData({...formData, location_type: v})}
                >
                  <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-800 border-green-500/20">
                    <SelectItem value="online" className="text-gray-200">🌐 Online</SelectItem>
                    <SelectItem value="in_person" className="text-gray-200">📍 In-Person</SelectItem>
                    <SelectItem value="hybrid" className="text-gray-200">🔄 Hybrid</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {(formData.location_type === 'in_person' || formData.location_type === 'hybrid') && (
                <>
                  <div>
                    <Label htmlFor="location_address" className="text-gray-300">Address</Label>
                    <Input
                      id="location_address"
                      value={formData.location_address}
                      onChange={(e) => setFormData({...formData, location_address: e.target.value})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="123 Main St, City, State 12345"
                    />
                  </div>

                  <div>
                    <Label htmlFor="location_details" className="text-gray-300">Location Details</Label>
                    <Textarea
                      id="location_details"
                      value={formData.location_details}
                      onChange={(e) => setFormData({...formData, location_details: e.target.value})}
                      className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                      placeholder="Building name, room number, parking instructions, etc."
                    />
                  </div>
                </>
              )}

              {formData.location_type === 'online' && (
                <Alert className="bg-cyan-500/10 border-cyan-500/30">
                  <AlertDescription className="text-cyan-300 text-sm">
                    💡 Online events will be accessible through the platform. Participants will see challenges and submit flags directly here.
                  </AlertDescription>
                </Alert>
              )}
            </TabsContent>

            {/* Registration Tab */}
            <TabsContent value="registration" className="space-y-4 mt-4">
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="registration_open"
                  checked={formData.registration_open}
                  onCheckedChange={(checked) => setFormData({...formData, registration_open: checked})}
                />
                <Label htmlFor="registration_open" className="text-gray-300 cursor-pointer">
                  Registration Open
                </Label>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="registration_start" className="text-gray-300">Registration Opens</Label>
                  <Input
                    id="registration_start"
                    type="datetime-local"
                    value={formData.registration_start}
                    onChange={(e) => setFormData({...formData, registration_start: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>

                <div>
                  <Label htmlFor="registration_end" className="text-gray-300">Registration Closes</Label>
                  <Input
                    id="registration_end"
                    type="datetime-local"
                    value={formData.registration_end}
                    onChange={(e) => setFormData({...formData, registration_end: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="max_participants" className="text-gray-300">Max Participants (Optional)</Label>
                <Input
                  id="max_participants"
                  type="number"
                  value={formData.max_participants || ''}
                  onChange={(e) => setFormData({...formData, max_participants: e.target.value ? parseInt(e.target.value) : null})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  placeholder="Leave empty for unlimited"
                />
                <p className="text-xs text-gray-500 mt-1">
                  Set a cap on total teams/individuals
                </p>
              </div>

              <div>
                <Label className="text-gray-300 mb-3 block">Challenges for this Event</Label>
                <div className="space-y-2 max-h-64 overflow-y-auto p-3 bg-gray-800/30 rounded-lg border border-green-500/10">
                  {challenges?.length === 0 ? (
                    <p className="text-gray-500 text-sm">No challenges available. Create challenges first.</p>
                  ) : (
                    challenges?.map(challenge => (
                      <div key={challenge.id} className="flex items-center space-x-2">
                        <Checkbox
                          id={`challenge-${challenge.id}`}
                          checked={formData.challenges.includes(challenge.id)}
                          onCheckedChange={() => toggleChallenge(challenge.id)}
                        />
                        <Label 
                          htmlFor={`challenge-${challenge.id}`} 
                          className="text-gray-300 cursor-pointer flex-1 flex items-center gap-2"
                        >
                          {challenge.name}
                          <Badge className="bg-blue-500/20 text-blue-400 text-xs">
                            {challenge.category}
                          </Badge>
                          <Badge variant="outline" className="text-xs">
                            {challenge.points} pts
                          </Badge>
                        </Label>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </TabsContent>

            {/* Leagues Tab */}
            <TabsContent value="leagues" className="space-y-4 mt-4">
              <Alert className="bg-purple-500/10 border-purple-500/30">
                <AlertDescription className="text-purple-300 text-sm">
                  ℹ️ Select which leagues can participate. Scoring and ranking will be separate for each league.
                </AlertDescription>
              </Alert>

              <div className="space-y-3">
                {leagues?.length === 0 ? (
                  <p className="text-gray-500">No leagues available. Create leagues first.</p>
                ) : (
                  leagues?.map(league => (
                    <div 
                      key={league.id} 
                      className="flex items-center space-x-3 p-3 bg-gray-800/50 rounded-lg border border-green-500/10"
                    >
                      <Checkbox
                        id={`league-${league.id}`}
                        checked={formData.participating_leagues.includes(league.id)}
                        onCheckedChange={() => toggleLeague(league.id)}
                      />
                      <Label 
                        htmlFor={`league-${league.id}`} 
                        className="text-gray-300 cursor-pointer flex-1 flex items-center gap-2"
                      >
                        <span className="text-xl">{league.icon || '🏆'}</span>
                        <div>
                          <div className="font-semibold">{league.name}</div>
                          <div className="text-xs text-gray-500">{league.description}</div>
                        </div>
                      </Label>
                      <Badge className="bg-purple-500/20 text-purple-400 border-purple-500/30">
                        {league.category.replace(/_/g, ' ')}
                      </Badge>
                    </div>
                  ))
                )}
              </div>
            </TabsContent>

            {/* Details Tab */}
            <TabsContent value="details" className="space-y-4 mt-4">
              {/* Sponsors Section */}
              <div className="space-y-3">
                <Label className="text-gray-300">Event Sponsors</Label>
                
                <div className="p-4 bg-gray-800/30 rounded-lg border border-green-500/10 space-y-3">
                  <div className="grid grid-cols-12 gap-2">
                    <div className="col-span-3">
                      <Input
                        placeholder="Sponsor name"
                        value={newSponsor.name}
                        onChange={(e) => setNewSponsor({...newSponsor, name: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-3">
                      <Input
                        placeholder="Logo URL"
                        value={newSponsor.logo_url}
                        onChange={(e) => setNewSponsor({...newSponsor, logo_url: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-3">
                      <Input
                        placeholder="Website"
                        value={newSponsor.website}
                        onChange={(e) => setNewSponsor({...newSponsor, website: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Select 
                        value={newSponsor.tier} 
                        onValueChange={(v) => setNewSponsor({...newSponsor, tier: v})}
                      >
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200 text-sm">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20">
                          <SelectItem value="platinum" className="text-gray-200">Platinum</SelectItem>
                          <SelectItem value="gold" className="text-gray-200">Gold</SelectItem>
                          <SelectItem value="silver" className="text-gray-200">Silver</SelectItem>
                          <SelectItem value="bronze" className="text-gray-200">Bronze</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="col-span-1">
                      <Button
                        type="button"
                        onClick={addSponsor}
                        size="sm"
                        className="w-full bg-green-600 hover:bg-green-700"
                      >
                        <Plus className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  {formData.sponsors.map((sponsor, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg border border-green-500/10"
                    >
                      <div className="flex items-center gap-3">
                        <Badge className={sponsorTierColors[sponsor.tier]}>
                          {sponsor.tier}
                        </Badge>
                        <div>
                          <div className="font-semibold text-gray-200">{sponsor.name}</div>
                          {sponsor.website && (
                            <a 
                              href={sponsor.website} 
                              target="_blank" 
                              rel="noopener noreferrer"
                              className="text-xs text-cyan-400 hover:text-cyan-300"
                            >
                              {sponsor.website}
                            </a>
                          )}
                        </div>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeSponsor(index)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ))}
                  {formData.sponsors.length === 0 && (
                    <p className="text-center text-gray-500 py-2 text-sm">No sponsors added</p>
                  )}
                </div>
              </div>

              {/* Prizes Section */}
              <div className="space-y-3">
                <Label className="text-gray-300">Prizes</Label>
                
                <div className="p-4 bg-gray-800/30 rounded-lg border border-green-500/10 space-y-3">
                  <div className="grid grid-cols-12 gap-2">
                    <div className="col-span-2">
                      <Input
                        type="number"
                        placeholder="Place"
                        value={newPrize.place}
                        onChange={(e) => setNewPrize({...newPrize, place: parseInt(e.target.value)})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-5">
                      <Input
                        placeholder="Description"
                        value={newPrize.description}
                        onChange={(e) => setNewPrize({...newPrize, description: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-4">
                      <Input
                        placeholder="Value (e.g., $500)"
                        value={newPrize.value}
                        onChange={(e) => setNewPrize({...newPrize, value: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-1">
                      <Button
                        type="button"
                        onClick={addPrize}
                        size="sm"
                        className="w-full bg-green-600 hover:bg-green-700"
                      >
                        <Plus className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  {formData.prizes.sort((a, b) => a.place - b.place).map((prize, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg border border-green-500/10"
                    >
                      <div className="flex items-center gap-3">
                        <Badge className={
                          prize.place === 1 ? 'bg-yellow-500/20 text-yellow-400' :
                          prize.place === 2 ? 'bg-gray-400/20 text-gray-300' :
                          prize.place === 3 ? 'bg-orange-500/20 text-orange-400' :
                          'bg-blue-500/20 text-blue-400'
                        }>
                          {prize.place === 1 ? '🥇' : prize.place === 2 ? '🥈' : prize.place === 3 ? '🥉' : `#${prize.place}`}
                        </Badge>
                        <div>
                          <div className="font-semibold text-gray-200">{prize.description}</div>
                          {prize.value && (
                            <div className="text-xs text-green-400">{prize.value}</div>
                          )}
                        </div>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removePrize(index)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ))}
                  {formData.prizes.length === 0 && (
                    <p className="text-center text-gray-500 py-2 text-sm">No prizes added</p>
                  )}
                </div>
              </div>

              {/* Rules Section */}
              <div>
                <Label htmlFor="rules" className="text-gray-300">Event Rules & Guidelines</Label>
                <Textarea
                  id="rules"
                  value={formData.rules}
                  onChange={(e) => setFormData({...formData, rules: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-32"
                  placeholder="Enter event rules, code of conduct, prohibited actions, etc."
                />
              </div>
            </TabsContent>
          </Tabs>

          {/* Form Actions */}
          <div className="flex gap-3 pt-4 border-t border-green-500/10">
            <Button
              type="button"
              variant="outline"
              onClick={onCancel}
              className="border-gray-600"
            >
              <X className="w-4 h-4 mr-2" />
              Cancel
            </Button>
            <Button
              type="submit"
              className="bg-green-600 hover:bg-green-700 flex-1"
              disabled={isProcessing}
            >
              <Save className="w-4 h-4 mr-2" />
              {editingEvent ? 'Update' : 'Create'} Event
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}