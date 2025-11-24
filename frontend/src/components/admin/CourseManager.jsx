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
import { Plus, Trash2, Edit, BookOpen, Eye, EyeOff, Save, X } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { useToast } from "@/components/ui/use-toast";
import { Switch } from "@/components/ui/switch";

export default function CourseManager({ courses, learningModules, targets, challenges }) {
  const [showForm, setShowForm] = useState(false);
  const [editingCourse, setEditingCourse] = useState(null);
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    category: 'web_security',
    difficulty_level: 'beginner',
    estimated_hours: 0,
    prerequisites: [],
    learning_objectives: [''],
    modules: [],
    instructor_id: '',
    is_published: false,
    enrollment_type: 'open',
    tags: [],
    thumbnail_url: ''
  });

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const createCourseMutation = useMutation({
    mutationFn: (data) => base44.entities.Course.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['courses']);
      resetForm();
      toast({ title: "Course Created", description: "The new course has been added." });
    },
  });

  const updateCourseMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Course.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['courses']);
      resetForm();
      toast({ title: "Course Updated", description: "Course has been updated." });
    },
  });

  const deleteCourseMutation = useMutation({
    mutationFn: (id) => base44.entities.Course.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['courses']);
      toast({ title: "Course Deleted", description: "Course has been removed." });
    },
  });

  const resetForm = () => {
    setFormData({
      title: '',
      description: '',
      category: 'web_security',
      difficulty_level: 'beginner',
      estimated_hours: 0,
      prerequisites: [],
      learning_objectives: [''],
      modules: [],
      instructor_id: '',
      is_published: false,
      enrollment_type: 'open',
      tags: [],
      thumbnail_url: ''
    });
    setEditingCourse(null);
    setShowForm(false);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const objectives = formData.learning_objectives.filter(o => o.trim() !== '');
    
    if (editingCourse) {
      updateCourseMutation.mutate({
        id: editingCourse.id,
        data: { ...formData, learning_objectives: objectives }
      });
    } else {
      createCourseMutation.mutate({ ...formData, learning_objectives: objectives });
    }
  };

  const handleEdit = (course) => {
    setEditingCourse(course);
    setFormData({
      title: course.title,
      description: course.description,
      category: course.category,
      difficulty_level: course.difficulty_level,
      estimated_hours: course.estimated_hours || 0,
      prerequisites: course.prerequisites || [],
      learning_objectives: course.learning_objectives?.length > 0 ? course.learning_objectives : [''],
      modules: course.modules || [],
      instructor_id: course.instructor_id || '',
      is_published: course.is_published || false,
      enrollment_type: course.enrollment_type || 'open',
      tags: course.tags || [],
      thumbnail_url: course.thumbnail_url || ''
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
            <CardTitle className="text-green-400">Course Management</CardTitle>
            <Button
              onClick={() => { setShowForm(!showForm); setEditingCourse(null); }}
              className="bg-green-600 hover:bg-green-700"
            >
              <Plus className="w-4 h-4 mr-2" />
              Create Course
            </Button>
          </div>
        </CardHeader>
        {showForm && (
          <CardContent className="border-t border-green-500/10">
            <form onSubmit={handleSubmit} className="space-y-4 mt-6">
              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="title" className="text-gray-300">Course Title *</Label>
                  <Input
                    id="title"
                    value={formData.title}
                    onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    required
                  />
                </div>
                <div>
                  <Label htmlFor="estimated_hours" className="text-gray-300">Estimated Hours</Label>
                  <Input
                    id="estimated_hours"
                    type="number"
                    value={formData.estimated_hours}
                    onChange={(e) => setFormData({ ...formData, estimated_hours: parseFloat(e.target.value) })}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="description" className="text-gray-300">Description</Label>
                <Textarea
                  id="description"
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-24"
                  required
                />
              </div>

              <div className="grid md:grid-cols-3 gap-4">
                <div>
                  <Label htmlFor="category" className="text-gray-300">Category</Label>
                  <Select value={formData.category} onValueChange={(v) => setFormData({ ...formData, category: v })}>
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectItem value="web_security" className="text-gray-200">Web Security</SelectItem>
                      <SelectItem value="cryptography" className="text-gray-200">Cryptography</SelectItem>
                      <SelectItem value="forensics" className="text-gray-200">Forensics</SelectItem>
                      <SelectItem value="exploitation" className="text-gray-200">Exploitation</SelectItem>
                      <SelectItem value="reverse_engineering" className="text-gray-200">Reverse Engineering</SelectItem>
                      <SelectItem value="network_security" className="text-gray-200">Network Security</SelectItem>
                      <SelectItem value="cloud_security" className="text-gray-200">Cloud Security</SelectItem>
                      <SelectItem value="mobile_security" className="text-gray-200">Mobile Security</SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div>
                  <Label htmlFor="difficulty" className="text-gray-300">Difficulty</Label>
                  <Select value={formData.difficulty_level} onValueChange={(v) => setFormData({ ...formData, difficulty_level: v })}>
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
                  <Label htmlFor="enrollment" className="text-gray-300">Enrollment</Label>
                  <Select value={formData.enrollment_type} onValueChange={(v) => setFormData({ ...formData, enrollment_type: v })}>
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectItem value="open" className="text-gray-200">Open</SelectItem>
                      <SelectItem value="invite_only" className="text-gray-200">Invite Only</SelectItem>
                      <SelectItem value="paid" className="text-gray-200">Paid</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div>
                <Label className="text-gray-300 mb-2 block">Learning Objectives</Label>
                {formData.learning_objectives.map((obj, index) => (
                  <div key={index} className="flex gap-2 mb-2">
                    <Input
                      value={obj}
                      onChange={(e) => {
                        const newObjs = [...formData.learning_objectives];
                        newObjs[index] = e.target.value;
                        setFormData({ ...formData, learning_objectives: newObjs });
                      }}
                      placeholder={`Objective ${index + 1}`}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                    />
                    {index === formData.learning_objectives.length - 1 && (
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => setFormData({ ...formData, learning_objectives: [...formData.learning_objectives, ''] })}
                        className="border-green-500/30"
                      >
                        <Plus className="w-4 h-4" />
                      </Button>
                    )}
                  </div>
                ))}
              </div>

              <div className="flex items-center gap-3">
                <Switch
                  checked={formData.is_published}
                  onCheckedChange={(checked) => setFormData({ ...formData, is_published: checked })}
                />
                <Label className="text-gray-300">
                  {formData.is_published ? 'Published (visible to students)' : 'Draft (not visible)'}
                </Label>
              </div>

              <div className="flex gap-3">
                <Button type="submit" className="bg-green-600 hover:bg-green-700">
                  <Save className="w-4 h-4 mr-2" />
                  {editingCourse ? 'Update' : 'Create'} Course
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

      {/* Courses List */}
      <div className="grid gap-4">
        {courses.map((course, index) => (
          <motion.div
            key={course.id}
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: index * 0.05 }}
          >
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardContent className="p-6">
                <div className="flex justify-between items-start">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <h3 className="text-xl font-bold text-gray-200">{course.title}</h3>
                      <Badge className={difficultyColors[course.difficulty_level]}>
                        {course.difficulty_level}
                      </Badge>
                      <Badge className="bg-blue-500/20 text-blue-400">
                        {course.category.replace('_', ' ')}
                      </Badge>
                      {course.is_published ? (
                        <Badge className="bg-green-500/20 text-green-400">
                          <Eye className="w-3 h-3 mr-1" />
                          Published
                        </Badge>
                      ) : (
                        <Badge className="bg-gray-500/20 text-gray-400">
                          <EyeOff className="w-3 h-3 mr-1" />
                          Draft
                        </Badge>
                      )}
                    </div>
                    <p className="text-gray-400 text-sm mb-3">{course.description}</p>
                    <div className="flex gap-4 text-sm text-gray-500">
                      <span>⏱️ {course.estimated_hours}h</span>
                      <span>📚 {course.modules?.length || 0} modules</span>
                      <span>🎓 {course.enrollment_type}</span>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => handleEdit(course)}
                      className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                    >
                      <Edit className="w-4 h-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => deleteCourseMutation.mutate(course.id)}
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
