import React, { useState } from 'react';
//import { base44 } from "@/api/base44Client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Plus, Trash2, Edit, Save, X } from "lucide-react";
import { motion } from "framer-motion";
import { useToast } from "@/components/ui/use-toast";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function LearningModuleManager({ modules, targets, challenges, courses, isPracticeMode = false }) {
  const [showForm, setShowForm] = useState(false);
  const [editingModule, setEditingModule] = useState(null);
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    module_type: 'lab',
    target_id: '',
    challenge_id: '',
    content: {
      theory: '',
      lab_guide: '',
      hints: [],
      walkthrough: '',
      video_url: '',
      resources: []
    },
    learning_objectives: [''],
    skills_covered: [''],
    estimated_minutes: 0,
    difficulty: 'beginner',
    completion_criteria: {
      requires_flag: false,
      requires_quiz_pass: false,
      minimum_time_minutes: 0,
      quiz_questions: []
    },
    order_index: 0
  });

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const createModuleMutation = useMutation({
    mutationFn: (data) => base44.entities.LearningModule.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['learning-modules']);
      resetForm();
      toast({ title: "Module Created", description: `New ${isPracticeMode ? 'practice' : 'learning'} module added.` });
    },
  });

  const updateModuleMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.LearningModule.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['learning-modules']);
      resetForm();
      toast({ title: "Module Updated", description: "Module has been updated." });
    },
  });

  const deleteModuleMutation = useMutation({
    mutationFn: (id) => base44.entities.LearningModule.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['learning-modules']);
      toast({ title: "Module Deleted", description: "Module has been removed." });
    },
  });

  const resetForm = () => {
    setFormData({
      title: '',
      description: '',
      module_type: 'lab',
      target_id: '',
      challenge_id: '',
      content: {
        theory: '',
        lab_guide: '',
        hints: [],
        walkthrough: '',
        video_url: '',
        resources: []
      },
      learning_objectives: [''],
      skills_covered: [''],
      estimated_minutes: 0,
      difficulty: 'beginner',
      completion_criteria: {
        requires_flag: false,
        requires_quiz_pass: false,
        minimum_time_minutes: 0,
        quiz_questions: []
      },
      order_index: 0
    });
    setEditingModule(null);
    setShowForm(false);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const objectives = formData.learning_objectives.filter(o => o.trim() !== '');
    const skills = formData.skills_covered.filter(s => s.trim() !== '');
    
    if (editingModule) {
      updateModuleMutation.mutate({
        id: editingModule.id,
        data: { ...formData, learning_objectives: objectives, skills_covered: skills }
      });
    } else {
      createModuleMutation.mutate({ ...formData, learning_objectives: objectives, skills_covered: skills });
    }
  };

  const handleEdit = (module) => {
    setEditingModule(module);
    setFormData({
      title: module.title,
      description: module.description,
      module_type: module.module_type,
      target_id: module.target_id || '',
      challenge_id: module.challenge_id || '',
      content: module.content || {
        theory: '',
        lab_guide: '',
        hints: [],
        walkthrough: '',
        video_url: '',
        resources: []
      },
      learning_objectives: module.learning_objectives?.length > 0 ? module.learning_objectives : [''],
      skills_covered: module.skills_covered?.length > 0 ? module.skills_covered : [''],
      estimated_minutes: module.estimated_minutes || 0,
      difficulty: module.difficulty,
      completion_criteria: module.completion_criteria || {
        requires_flag: false,
        requires_quiz_pass: false,
        minimum_time_minutes: 0,
        quiz_questions: []
      },
      order_index: module.order_index || 0
    });
    setShowForm(true);
  };

  const difficultyColors = {
    beginner: "bg-green-500/20 text-green-400",
    intermediate: "bg-yellow-500/20 text-yellow-400",
    advanced: "bg-orange-500/20 text-orange-400",
    expert: "bg-red-500/20 text-red-400"
  };

  return (
    <div className="space-y-6">
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400">
              {isPracticeMode ? 'Practice Boxes' : 'Learning Modules'}
            </CardTitle>
            <Button
              onClick={() => { setShowForm(!showForm); setEditingModule(null); }}
              className="bg-green-600 hover:bg-green-700"
            >
              <Plus className="w-4 h-4 mr-2" />
              Create {isPracticeMode ? 'Practice Box' : 'Module'}
            </Button>
          </div>
        </CardHeader>
        {showForm && (
          <CardContent className="border-t border-green-500/10">
            <form onSubmit={handleSubmit} className="space-y-4 mt-6">
              <Tabs defaultValue="basic" className="w-full">
                <TabsList className="grid w-full grid-cols-3 bg-gray-800 border border-green-500/20">
                  <TabsTrigger value="basic">Basic Info</TabsTrigger>
                  <TabsTrigger value="content">Content</TabsTrigger>
                  <TabsTrigger value="completion">Completion</TabsTrigger>
                </TabsList>

                <TabsContent value="basic" className="space-y-4 mt-4">
                  <div className="grid md:grid-cols-2 gap-4">
                    <div>
                      <Label htmlFor="title" className="text-gray-300">Title *</Label>
                      <Input
                        id="title"
                        value={formData.title}
                        onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                        className="bg-gray-800 border-green-500/20 text-gray-200"
                        required
                      />
                    </div>
                    <div>
                      <Label htmlFor="module_type" className="text-gray-300">Type</Label>
                      <Select value={formData.module_type} onValueChange={(v) => setFormData({ ...formData, module_type: v })}>
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectItem value="lesson" className="text-gray-200">Lesson</SelectItem>
                          <SelectItem value="lab" className="text-gray-200">Lab</SelectItem>
                          <SelectItem value="challenge" className="text-gray-200">Challenge</SelectItem>
                          <SelectItem value="assessment" className="text-gray-200">Assessment</SelectItem>
                          <SelectItem value="reading" className="text-gray-200">Reading</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </div>

                  <div>
                    <Label htmlFor="description" className="text-gray-300">Description</Label>
                    <Textarea
                      id="description"
                      value={formData.description}
                      onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                      className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                    />
                  </div>

                  <div className="grid md:grid-cols-3 gap-4">
                    <div>
                      <Label htmlFor="difficulty" className="text-gray-300">Difficulty</Label>
                      <Select value={formData.difficulty} onValueChange={(v) => setFormData({ ...formData, difficulty: v })}>
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectItem value="beginner" className="text-gray-200">Beginner</SelectItem>
                          <SelectItem value="intermediate" className="text-gray-200">Intermediate</SelectItem>
                          <SelectItem value="advanced" className="text-gray-200">Advanced</SelectItem>
                          <SelectItem value="expert" className="text-gray-200">Expert</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    <div>
                      <Label htmlFor="estimated_minutes" className="text-gray-300">Est. Minutes</Label>
                      <Input
                        id="estimated_minutes"
                        type="number"
                        value={formData.estimated_minutes}
                        onChange={(e) => setFormData({ ...formData, estimated_minutes: parseInt(e.target.value) })}
                        className="bg-gray-800 border-green-500/20 text-gray-200"
                      />
                    </div>

                    <div>
                      <Label htmlFor="order_index" className="text-gray-300">Order</Label>
                      <Input
                        id="order_index"
                        type="number"
                        value={formData.order_index}
                        onChange={(e) => setFormData({ ...formData, order_index: parseInt(e.target.value) })}
                        className="bg-gray-800 border-green-500/20 text-gray-200"
                      />
                    </div>
                  </div>

                  <div className="grid md:grid-cols-2 gap-4">
                    <div>
                      <Label htmlFor="target" className="text-gray-300">Target/VM</Label>
                      <Select value={formData.target_id} onValueChange={(v) => setFormData({ ...formData, target_id: v })}>
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectValue placeholder="Select target" />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectItem value={null} className="text-gray-200">None</SelectItem>
                          {targets.map(t => (
                            <SelectItem key={t.id} value={t.id} className="text-gray-200">{t.name}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>

                    <div>
                      <Label htmlFor="challenge" className="text-gray-300">Challenge</Label>
                      <Select value={formData.challenge_id} onValueChange={(v) => setFormData({ ...formData, challenge_id: v })}>
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectValue placeholder="Select challenge" />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectItem value={null} className="text-gray-200">None</SelectItem>
                          {challenges.map(c => (
                            <SelectItem key={c.id} value={c.id} className="text-gray-200">{c.name}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                </TabsContent>

                <TabsContent value="content" className="space-y-4 mt-4">
                  <div>
                    <Label htmlFor="theory" className="text-gray-300">Theory/Lesson Content</Label>
                    <Textarea
                      id="theory"
                      value={formData.content.theory}
                      onChange={(e) => setFormData({ ...formData, content: { ...formData.content, theory: e.target.value } })}
                      className="bg-gray-800 border-green-500/20 text-gray-200 h-32"
                      placeholder="Markdown supported..."
                    />
                  </div>

                  <div>
                    <Label htmlFor="lab_guide" className="text-gray-300">Lab Guide</Label>
                    <Textarea
                      id="lab_guide"
                      value={formData.content.lab_guide}
                      onChange={(e) => setFormData({ ...formData, content: { ...formData.content, lab_guide: e.target.value } })}
                      className="bg-gray-800 border-green-500/20 text-gray-200 h-32"
                      placeholder="Step-by-step lab instructions..."
                    />
                  </div>

                  <div>
                    <Label htmlFor="walkthrough" className="text-gray-300">Walkthrough (Hidden until completion)</Label>
                    <Textarea
                      id="walkthrough"
                      value={formData.content.walkthrough}
                      onChange={(e) => setFormData({ ...formData, content: { ...formData.content, walkthrough: e.target.value } })}
                      className="bg-gray-800 border-green-500/20 text-gray-200 h-32"
                      placeholder="Full solution walkthrough..."
                    />
                  </div>

                  <div>
                    <Label htmlFor="video_url" className="text-gray-300">Video URL</Label>
                    <Input
                      id="video_url"
                      value={formData.content.video_url}
                      onChange={(e) => setFormData({ ...formData, content: { ...formData.content, video_url: e.target.value } })}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="https://youtube.com/..."
                    />
                  </div>
                </TabsContent>

                <TabsContent value="completion" className="space-y-4 mt-4">
                  <div className="grid md:grid-cols-2 gap-4">
                    <div className="flex items-center gap-3">
                      <input
                        type="checkbox"
                        checked={formData.completion_criteria.requires_flag}
                        onChange={(e) => setFormData({ 
                          ...formData, 
                          completion_criteria: { 
                            ...formData.completion_criteria, 
                            requires_flag: e.target.checked 
                          } 
                        })}
                        className="w-4 h-4"
                      />
                      <Label className="text-gray-300">Requires Flag Capture</Label>
                    </div>

                    <div className="flex items-center gap-3">
                      <input
                        type="checkbox"
                        checked={formData.completion_criteria.requires_quiz_pass}
                        onChange={(e) => setFormData({ 
                          ...formData, 
                          completion_criteria: { 
                            ...formData.completion_criteria, 
                            requires_quiz_pass: e.target.checked 
                          } 
                        })}
                        className="w-4 h-4"
                      />
                      <Label className="text-gray-300">Requires Quiz Pass</Label>
                    </div>
                  </div>

                  <div>
                    <Label htmlFor="min_time" className="text-gray-300">Minimum Time (minutes)</Label>
                    <Input
                      id="min_time"
                      type="number"
                      value={formData.completion_criteria.minimum_time_minutes}
                      onChange={(e) => setFormData({ 
                        ...formData, 
                        completion_criteria: { 
                          ...formData.completion_criteria, 
                          minimum_time_minutes: parseInt(e.target.value) 
                        } 
                      })}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                    />
                  </div>
                </TabsContent>
              </Tabs>

              <div className="flex gap-3 pt-4 border-t border-green-500/10">
                <Button type="submit" className="bg-green-600 hover:bg-green-700">
                  <Save className="w-4 h-4 mr-2" />
                  {editingModule ? 'Update' : 'Create'} Module
                </Button>
                <Button type="button" variant="outline" onClick={resetForm} className="border-gray-600">
                  <X className="w-4 h-4 mr-2" />
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        )}
      </Card>

      {/* Modules List */}
      <div className="grid gap-4">
        {modules.map((module, index) => (
          <motion.div
            key={module.id}
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: index * 0.05 }}
          >
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardContent className="p-6">
                <div className="flex justify-between items-start">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <h3 className="text-xl font-bold text-gray-200">{module.title}</h3>
                      <Badge className={difficultyColors[module.difficulty]}>
                        {module.difficulty}
                      </Badge>
                      <Badge className="bg-blue-500/20 text-blue-400">
                        {module.module_type}
                      </Badge>
                      {module.estimated_minutes && (
                        <Badge variant="outline" className="text-gray-400">
                          {module.estimated_minutes} min
                        </Badge>
                      )}
                    </div>
                    <p className="text-gray-400 text-sm mb-3">{module.description}</p>
                    <div className="flex gap-3 text-sm text-gray-500">
                      {module.target_id && <span>🎯 Target Assigned</span>}
                      {module.challenge_id && <span>🏆 Challenge Linked</span>}
                      {module.content?.theory && <span>📖 Theory</span>}
                      {module.content?.lab_guide && <span>🧪 Lab Guide</span>}
                      {module.content?.walkthrough && <span>🚶 Walkthrough</span>}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => handleEdit(module)}
                      className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                    >
                      <Edit className="w-4 h-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => deleteModuleMutation.mutate(module.id)}
                      className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
