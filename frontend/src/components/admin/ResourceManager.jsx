import React, { useState } from 'react';
// import { base44 } from "@/api/base44Client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Plus, Trash2, Edit, Zap, Droplet, Factory, Database, DollarSign, Truck, Heart, Building, Wheat, Radio, Save, X } from "lucide-react";
import { useToast } from "@/components/ui/use-toast";
import { motion } from "framer-motion";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const RESOURCE_ICONS_MAP = {
  energy: Zap,
  water: Droplet,
  manufacturing: Factory,
  data: Database,
  financial: DollarSign,
  logistics: Truck,
  medical: Heart,
  administrative: Building,
  food: Wheat,
  communications: Radio
};

const CRITICAL_INFRASTRUCTURE_SECTORS = [
  "Chemical", "Commercial Facilities", "Communications", "Critical Manufacturing",
  "Dams", "Defense Industrial Base", "Emergency Services", "Energy",
  "Financial Services", "Food and Agriculture", "Government Facilities",
  "Healthcare and Public Health", "Information Technology",
  "Nuclear Reactors, Materials, and Waste", "Transportation Systems",
  "Water and Wastewater Systems"
];

function ResourceTypeForm({ onSubmit, onCancel, editingType, isProcessing }) {
  const [formData, setFormData] = useState(editingType || {
    name: '',
    unit: '',
    category: 'energy',
    icon: '⚡',
    base_value: 1,
    is_tradeable: true,
    decay_rate: 0,
    storage_capacity_default: 0,
    critical_infrastructure_sectors: []
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit(formData);
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-gray-800/50 border border-green-500/20 p-6 rounded-lg"
    >
      <h3 className="text-xl font-bold text-green-400 mb-4">
        {editingType ? 'Edit' : 'Create'} Resource Type
      </h3>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <Label htmlFor="name" className="text-gray-300">Resource Name *</Label>
            <Input
              id="name"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              placeholder="Electric Power"
              required
            />
          </div>

          <div>
            <Label htmlFor="unit" className="text-gray-300">Unit of Measurement *</Label>
            <Input
              id="unit"
              value={formData.unit}
              onChange={(e) => setFormData({ ...formData, unit: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              placeholder="MWh, gallons, units/hr"
              required
            />
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-4">
          <div>
            <Label htmlFor="category" className="text-gray-300">Category *</Label>
            <Select value={formData.category} onValueChange={(v) => setFormData({ ...formData, category: v })}>
              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="bg-gray-800 border-green-500/20">
                <SelectItem value="energy" className="text-gray-200">⚡ Energy</SelectItem>
                <SelectItem value="water" className="text-gray-200">💧 Water</SelectItem>
                <SelectItem value="manufacturing" className="text-gray-200">🏭 Manufacturing</SelectItem>
                <SelectItem value="data" className="text-gray-200">💾 Data</SelectItem>
                <SelectItem value="financial" className="text-gray-200">💰 Financial</SelectItem>
                <SelectItem value="logistics" className="text-gray-200">🚚 Logistics</SelectItem>
                <SelectItem value="medical" className="text-gray-200">❤️ Medical</SelectItem>
                <SelectItem value="administrative" className="text-gray-200">🏢 Administrative</SelectItem>
                <SelectItem value="food" className="text-gray-200">🌾 Food</SelectItem>
                <SelectItem value="communications" className="text-gray-200">📡 Communications</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div>
            <Label htmlFor="icon" className="text-gray-300">Icon/Emoji</Label>
            <Input
              id="icon"
              value={formData.icon}
              onChange={(e) => setFormData({ ...formData, icon: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              placeholder="⚡"
            />
          </div>

          <div>
            <Label htmlFor="base_value" className="text-gray-300">Base Value</Label>
            <Input
              id="base_value"
              type="number"
              step="0.01"
              value={formData.base_value}
              onChange={(e) => setFormData({ ...formData, base_value: parseFloat(e.target.value) })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-4">
          <div>
            <Label htmlFor="decay_rate" className="text-gray-300">Decay Rate (%/hour)</Label>
            <Input
              id="decay_rate"
              type="number"
              min="0"
              max="100"
              step="0.1"
              value={formData.decay_rate}
              onChange={(e) => setFormData({ ...formData, decay_rate: parseFloat(e.target.value) })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
          </div>

          <div>
            <Label htmlFor="storage_capacity_default" className="text-gray-300">Default Storage (0=unlimited)</Label>
            <Input
              id="storage_capacity_default"
              type="number"
              min="0"
              value={formData.storage_capacity_default}
              onChange={(e) => setFormData({ ...formData, storage_capacity_default: parseFloat(e.target.value) })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
          </div>

          <div className="flex items-center gap-3 pt-6">
            <Switch
              checked={formData.is_tradeable}
              onCheckedChange={(checked) => setFormData({ ...formData, is_tradeable: checked })}
            />
            <Label className="text-gray-300">Tradeable</Label>
          </div>
        </div>

        <div>
          <Label className="text-gray-300 mb-2 block">Critical Infrastructure Sectors</Label>
          <div className="grid grid-cols-2 gap-2 p-4 bg-gray-900/50 rounded-lg max-h-48 overflow-y-auto">
            {CRITICAL_INFRASTRUCTURE_SECTORS.map(sector => (
              <label key={sector} className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer hover:text-green-400">
                <input
                  type="checkbox"
                  checked={formData.critical_infrastructure_sectors?.includes(sector)}
                  onChange={(e) => {
                    const sectors = formData.critical_infrastructure_sectors || [];
                    if (e.target.checked) {
                      setFormData({ ...formData, critical_infrastructure_sectors: [...sectors, sector] });
                    } else {
                      setFormData({ ...formData, critical_infrastructure_sectors: sectors.filter(s => s !== sector) });
                    }
                  }}
                  className="rounded"
                />
                {sector}
              </label>
            ))}
          </div>
        </div>

        <div className="flex gap-3">
          <Button type="submit" className="bg-green-600 hover:bg-green-700" disabled={isProcessing}>
            <Save className="w-4 h-4 mr-2" />
            {editingType ? 'Update' : 'Create'} Resource Type
          </Button>
          <Button type="button" variant="outline" onClick={onCancel} className="border-gray-600">
            <X className="w-4 h-4 mr-2" />
            Cancel
          </Button>
        </div>
      </form>
    </motion.div>
  );
}

function GeneratorForm({ onSubmit, onCancel, editingGenerator, isProcessing, targets, resourceTypes }) {
  const [formData, setFormData] = useState(editingGenerator || {
    target_id: '',
    resource_type_id: '',
    generation_rate: 10,
    control_mechanism: 'service_availability',
    requires_services: [],
    is_active: true,
    bonus_multipliers: []
  });

  const [newService, setNewService] = useState('');
  const [newBonus, setNewBonus] = useState({ condition: '', multiplier: 1.0, description: '' });

  const selectedTarget = targets.find(t => t.id === formData.target_id);

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit(formData);
  };

  const addService = () => {
    if (newService.trim()) {
      setFormData({
        ...formData,
        requires_services: [...(formData.requires_services || []), newService.trim()]
      });
      setNewService('');
    }
  };

  const removeService = (index) => {
    setFormData({
      ...formData,
      requires_services: formData.requires_services.filter((_, i) => i !== index)
    });
  };

  const addBonus = () => {
    if (newBonus.condition && newBonus.multiplier > 0) {
      setFormData({
        ...formData,
        bonus_multipliers: [...(formData.bonus_multipliers || []), { ...newBonus }]
      });
      setNewBonus({ condition: '', multiplier: 1.0, description: '' });
    }
  };

  const removeBonus = (index) => {
    setFormData({
      ...formData,
      bonus_multipliers: formData.bonus_multipliers.filter((_, i) => i !== index)
    });
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-gray-800/50 border border-green-500/20 p-6 rounded-lg"
    >
      <h3 className="text-xl font-bold text-green-400 mb-4">
        {editingGenerator ? 'Edit' : 'Create'} Resource Generator
      </h3>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <Label htmlFor="target_id" className="text-gray-300">Target/Infrastructure *</Label>
            <Select value={formData.target_id} onValueChange={(v) => setFormData({ ...formData, target_id: v })}>
              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                <SelectValue placeholder="Select target" />
              </SelectTrigger>
              <SelectContent className="bg-gray-800 border-green-500/20">
                {targets.map(t => (
                  <SelectItem key={t.id} value={t.id} className="text-gray-200">
                    {t.name} {t.critical_infrastructure_sector && `(${t.critical_infrastructure_sector})`}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div>
            <Label htmlFor="resource_type_id" className="text-gray-300">Resource Type *</Label>
            <Select value={formData.resource_type_id} onValueChange={(v) => setFormData({ ...formData, resource_type_id: v })}>
              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                <SelectValue placeholder="Select resource" />
              </SelectTrigger>
              <SelectContent className="bg-gray-800 border-green-500/20">
                {resourceTypes.map(rt => (
                  <SelectItem key={rt.id} value={rt.id} className="text-gray-200">
                    {rt.icon} {rt.name} ({rt.unit}/hr)
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-4">
          <div>
            <Label htmlFor="generation_rate" className="text-gray-300">Generation Rate (per hour) *</Label>
            <Input
              id="generation_rate"
              type="number"
              step="0.01"
              value={formData.generation_rate}
              onChange={(e) => setFormData({ ...formData, generation_rate: parseFloat(e.target.value) })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              required
            />
          </div>

          <div>
            <Label htmlFor="control_mechanism" className="text-gray-300">Control Mechanism *</Label>
            <Select value={formData.control_mechanism} onValueChange={(v) => setFormData({ ...formData, control_mechanism: v })}>
              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="bg-gray-800 border-green-500/20">
                <SelectItem value="service_availability" className="text-gray-200">Service Availability</SelectItem>
                <SelectItem value="authentication" className="text-gray-200">Authentication</SelectItem>
                <SelectItem value="flag_capture" className="text-gray-200">Flag Capture</SelectItem>
                <SelectItem value="continuous" className="text-gray-200">Continuous</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-3 pt-6">
            <Switch
              checked={formData.is_active}
              onCheckedChange={(checked) => setFormData({ ...formData, is_active: checked })}
            />
            <Label className="text-gray-300">Active</Label>
          </div>
        </div>

        {/* Required Services */}
        <div>
          <Label className="text-gray-300 mb-2 block">Required Services</Label>
          <div className="flex gap-2 mb-2">
            <Input
              value={newService}
              onChange={(e) => setNewService(e.target.value)}
              placeholder="Service name (e.g., SSH, HTTP)"
              className="bg-gray-800 border-green-500/20 text-gray-200"
              onKeyPress={(e) => e.key === 'Enter' && (e.preventDefault(), addService())}
            />
            <Button type="button" onClick={addService} className="bg-green-600 hover:bg-green-700">
              <Plus className="w-4 h-4" />
            </Button>
          </div>
          {selectedTarget?.scored_services && selectedTarget.scored_services.length > 0 && (
            <p className="text-xs text-gray-500 mb-2">
              Available services on this target: {selectedTarget.scored_services.map(s => s.name).join(', ')}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {formData.requires_services?.map((service, index) => (
              <Badge key={index} className="bg-blue-500/20 text-blue-400">
                {service}
                <button
                  type="button"
                  onClick={() => removeService(index)}
                  className="ml-2 hover:text-red-400"
                >
                  ×
                </button>
              </Badge>
            ))}
          </div>
        </div>

        {/* Bonus Multipliers */}
        <div>
          <Label className="text-gray-300 mb-2 block">Bonus Multipliers (Tech Tree)</Label>
          <div className="space-y-2 mb-2">
            <Input
              value={newBonus.condition}
              onChange={(e) => setNewBonus({ ...newBonus, condition: e.target.value })}
              placeholder="Condition (e.g., 'controls_3_power_plants')"
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
            <div className="grid grid-cols-2 gap-2">
              <Input
                type="number"
                step="0.1"
                value={newBonus.multiplier}
                onChange={(e) => setNewBonus({ ...newBonus, multiplier: parseFloat(e.target.value) })}
                placeholder="Multiplier (e.g., 1.5)"
                className="bg-gray-800 border-green-500/20 text-gray-200"
              />
              <Input
                value={newBonus.description}
                onChange={(e) => setNewBonus({ ...newBonus, description: e.target.value })}
                placeholder="Description"
                className="bg-gray-800 border-green-500/20 text-gray-200"
              />
            </div>
            <Button type="button" onClick={addBonus} size="sm" className="bg-yellow-600 hover:bg-yellow-700 w-full">
              <Plus className="w-4 h-4 mr-2" />
              Add Bonus
            </Button>
          </div>
          <div className="space-y-2">
            {formData.bonus_multipliers?.map((bonus, index) => (
              <div key={index} className="p-2 bg-gray-900/50 rounded border border-yellow-500/20 flex justify-between items-center">
                <div>
                  <p className="text-sm text-gray-200">{bonus.condition}</p>
                  <p className="text-xs text-gray-500">×{bonus.multiplier} - {bonus.description}</p>
                </div>
                <button
                  type="button"
                  onClick={() => removeBonus(index)}
                  className="text-red-400 hover:text-red-300"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="flex gap-3">
          <Button type="submit" className="bg-green-600 hover:bg-green-700" disabled={isProcessing}>
            <Save className="w-4 h-4 mr-2" />
            {editingGenerator ? 'Update' : 'Create'} Generator
          </Button>
          <Button type="button" variant="outline" onClick={onCancel} className="border-gray-600">
            <X className="w-4 h-4 mr-2" />
            Cancel
          </Button>
        </div>
      </form>
    </motion.div>
  );
}

export default function ResourceManager({ resourceTypes, generators, targets }) {
  const [showTypeForm, setShowTypeForm] = useState(false);
  const [editingType, setEditingType] = useState(null);
  const [showGeneratorForm, setShowGeneratorForm] = useState(false);
  const [editingGenerator, setEditingGenerator] = useState(null);

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const createResourceTypeMutation = useMutation({
    mutationFn: (data) => base44.entities.ResourceType.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['resource-types']);
      setShowTypeForm(false);
      setEditingType(null);
      toast({ title: "Resource Type Created", description: "New resource type added successfully." });
    },
  });

  const updateResourceTypeMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.ResourceType.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['resource-types']);
      setShowTypeForm(false);
      setEditingType(null);
      toast({ title: "Resource Type Updated", description: "Resource type updated successfully." });
    },
  });

  const deleteResourceTypeMutation = useMutation({
    mutationFn: (id) => base44.entities.ResourceType.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['resource-types']);
      toast({ title: "Resource Type Deleted", description: "Resource type removed." });
    },
  });

  const createGeneratorMutation = useMutation({
    mutationFn: (data) => base44.entities.ResourceGenerator.create({
      ...data,
      current_rate: 0,
      total_generated: 0,
      efficiency_multiplier: 1.0,
      denial_of_service_active: false
    }),
    onSuccess: () => {
      queryClient.invalidateQueries(['resource-generators']);
      setShowGeneratorForm(false);
      setEditingGenerator(null);
      toast({ title: "Generator Created", description: "New resource generator added successfully." });
    },
  });

  const updateGeneratorMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.ResourceGenerator.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['resource-generators']);
      setShowGeneratorForm(false);
      setEditingGenerator(null);
      toast({ title: "Generator Updated", description: "Generator updated successfully." });
    },
  });

  const deleteGeneratorMutation = useMutation({
    mutationFn: (id) => base44.entities.ResourceGenerator.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['resource-generators']);
      toast({ title: "Generator Deleted", description: "Generator removed." });
    },
  });

  const getResourceTypeName = (id) => {
    const rt = resourceTypes.find(r => r.id === id);
    return rt ? `${rt.icon} ${rt.name}` : 'Unknown';
  };

  const getTargetName = (id) => {
    const t = targets.find(target => target.id === id);
    return t ? t.name : 'Unknown';
  };

  return (
    <div className="space-y-6">
      <Tabs defaultValue="types" className="w-full">
        <TabsList className="grid w-full grid-cols-2 bg-gray-800 border border-green-500/20">
          <TabsTrigger value="types" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
            Resource Types
          </TabsTrigger>
          <TabsTrigger value="generators" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
            Generators
          </TabsTrigger>
        </TabsList>

        <TabsContent value="types" className="space-y-4 mt-4">
          <Card className="bg-gray-900/50 border-green-500/20">
            <CardHeader>
              <div className="flex justify-between items-center">
                <CardTitle className="text-green-400 flex items-center gap-2">
                  <Zap className="w-5 h-5" />
                  Resource Types ({resourceTypes.length})
                </CardTitle>
                <Button
                  onClick={() => { setShowTypeForm(!showTypeForm); setEditingType(null); }}
                  className="bg-green-600 hover:bg-green-700"
                >
                  <Plus className="w-4 h-4 mr-2" />
                  Add Resource Type
                </Button>
              </div>
            </CardHeader>
            {showTypeForm && (
              <CardContent className="border-t border-green-500/10 pt-6">
                <ResourceTypeForm
                  onSubmit={(data) => {
                    if (editingType) {
                      updateResourceTypeMutation.mutate({ id: editingType.id, data });
                    } else {
                      createResourceTypeMutation.mutate(data);
                    }
                  }}
                  onCancel={() => { setShowTypeForm(false); setEditingType(null); }}
                  editingType={editingType}
                  isProcessing={createResourceTypeMutation.isPending || updateResourceTypeMutation.isPending}
                />
              </CardContent>
            )}
          </Card>

          <div className="grid gap-4">
            {resourceTypes.map((rt, index) => {
              const Icon = RESOURCE_ICONS_MAP[rt.category] || Database;
              return (
                <motion.div
                  key={rt.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <Card className="bg-gray-900/50 border-green-500/20">
                    <CardContent className="p-6">
                      <div className="flex items-start justify-between">
                        <div className="flex-1">
                          <div className="flex items-center gap-3 mb-3">
                            <div className="p-2 bg-gray-800/50 rounded-lg">
                              <Icon className="w-6 h-6 text-green-400" />
                            </div>
                            <div>
                              <h3 className="text-xl font-bold text-gray-200">
                                {rt.icon} {rt.name}
                              </h3>
                              <div className="flex gap-2 mt-1">
                                <Badge className="bg-blue-500/20 text-blue-400">{rt.category}</Badge>
                                <Badge variant="outline">{rt.unit}</Badge>
                                {rt.is_tradeable && (
                                  <Badge className="bg-green-500/20 text-green-400">Tradeable</Badge>
                                )}
                              </div>
                            </div>
                          </div>

                          <div className="grid grid-cols-4 gap-4 text-sm">
                            <div>
                              <p className="text-gray-500">Base Value</p>
                              <p className="text-gray-200 font-semibold">${rt.base_value}</p>
                            </div>
                            {rt.decay_rate > 0 && (
                              <div>
                                <p className="text-gray-500">Decay Rate</p>
                                <p className="text-gray-200 font-semibold">{rt.decay_rate}%/hr</p>
                              </div>
                            )}
                            {rt.storage_capacity_default > 0 && (
                              <div>
                                <p className="text-gray-500">Default Storage</p>
                                <p className="text-gray-200 font-semibold">{rt.storage_capacity_default}</p>
                              </div>
                            )}
                          </div>

                          {rt.critical_infrastructure_sectors && rt.critical_infrastructure_sectors.length > 0 && (
                            <div className="mt-3">
                              <p className="text-xs text-gray-500 mb-2">CI Sectors:</p>
                              <div className="flex flex-wrap gap-1">
                                {rt.critical_infrastructure_sectors.map(sector => (
                                  <Badge key={sector} variant="outline" className="text-xs">
                                    {sector}
                                  </Badge>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>

                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => {
                              setEditingType(rt);
                              setShowTypeForm(true);
                            }}
                            className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                          >
                            <Edit className="w-4 h-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => deleteResourceTypeMutation.mutate(rt.id)}
                            className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}

            {resourceTypes.length === 0 && (
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardContent className="p-12 text-center">
                  <Zap className="w-12 h-12 mx-auto mb-4 text-gray-600 opacity-50" />
                  <p className="text-gray-500">No resource types defined yet</p>
                  <p className="text-sm text-gray-600 mt-2">Create resource types to enable the resource generation system</p>
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>

        <TabsContent value="generators" className="space-y-4 mt-4">
          <Card className="bg-gray-900/50 border-green-500/20">
            <CardHeader>
              <div className="flex justify-between items-center">
                <CardTitle className="text-green-400 flex items-center gap-2">
                  <Factory className="w-5 h-5" />
                  Resource Generators ({generators.length})
                </CardTitle>
                <Button
                  onClick={() => { setShowGeneratorForm(!showGeneratorForm); setEditingGenerator(null); }}
                  className="bg-green-600 hover:bg-green-700"
                  disabled={resourceTypes.length === 0 || targets.length === 0}
                >
                  <Plus className="w-4 h-4 mr-2" />
                  Add Generator
                </Button>
              </div>
            </CardHeader>
            {showGeneratorForm && (
              <CardContent className="border-t border-green-500/10 pt-6">
                <GeneratorForm
                  onSubmit={(data) => {
                    if (editingGenerator) {
                      updateGeneratorMutation.mutate({ id: editingGenerator.id, data });
                    } else {
                      createGeneratorMutation.mutate(data);
                    }
                  }}
                  onCancel={() => { setShowGeneratorForm(false); setEditingGenerator(null); }}
                  editingGenerator={editingGenerator}
                  isProcessing={createGeneratorMutation.isPending || updateGeneratorMutation.isPending}
                  targets={targets}
                  resourceTypes={resourceTypes}
                />
              </CardContent>
            )}
          </Card>

          <div className="grid gap-4">
            {generators.map((gen, index) => {
              const rt = resourceTypes.find(r => r.id === gen.resource_type_id);
              const Icon = rt ? RESOURCE_ICONS_MAP[rt.category] || Database : Factory;
              
              return (
                <motion.div
                  key={gen.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.05 }}
                >
                  <Card className="bg-gray-900/50 border-green-500/20">
                    <CardContent className="p-6">
                      <div className="flex items-start justify-between">
                        <div className="flex-1">
                          <div className="flex items-center gap-3 mb-3">
                            <div className="p-2 bg-gray-800/50 rounded-lg">
                              <Icon className="w-6 h-6 text-green-400" />
                            </div>
                            <div>
                              <h3 className="text-lg font-bold text-gray-200">
                                {getTargetName(gen.target_id)}
                              </h3>
                              <p className="text-sm text-gray-400">
                                Generates {getResourceTypeName(gen.resource_type_id)}
                              </p>
                            </div>
                          </div>

                          <div className="grid grid-cols-4 gap-4 text-sm mb-3">
                            <div>
                              <p className="text-gray-500">Generation Rate</p>
                              <p className="text-green-400 font-semibold">
                                {gen.generation_rate} {rt?.unit}/hr
                              </p>
                            </div>
                            <div>
                              <p className="text-gray-500">Control</p>
                              <p className="text-gray-200 font-semibold">
                                {gen.control_mechanism.replace('_', ' ')}
                              </p>
                            </div>
                            <div>
                              <p className="text-gray-500">Total Generated</p>
                              <p className="text-gray-200 font-semibold">
                                {gen.total_generated || 0}
                              </p>
                            </div>
                            <div>
                              <p className="text-gray-500">Status</p>
                              <Badge className={gen.is_active ? "bg-green-500/20 text-green-400" : "bg-gray-500/20 text-gray-400"}>
                                {gen.is_active ? 'Active' : 'Inactive'}
                              </Badge>
                            </div>
                          </div>

                          {gen.requires_services && gen.requires_services.length > 0 && (
                            <div className="mb-2">
                              <p className="text-xs text-gray-500 mb-1">Required Services:</p>
                              <div className="flex flex-wrap gap-1">
                                {gen.requires_services.map(service => (
                                  <Badge key={service} variant="outline" className="text-xs">
                                    {service}
                                  </Badge>
                                ))}
                              </div>
                            </div>
                          )}

                          {gen.bonus_multipliers && gen.bonus_multipliers.length > 0 && (
                            <div>
                              <p className="text-xs text-gray-500 mb-1">Bonuses:</p>
                              {gen.bonus_multipliers.map((bonus, idx) => (
                                <p key={idx} className="text-xs text-yellow-400">
                                  ⭐ ×{bonus.multiplier} - {bonus.description}
                                </p>
                              ))}
                            </div>
                          )}
                        </div>

                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => {
                              setEditingGenerator(gen);
                              setShowGeneratorForm(true);
                            }}
                            className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                          >
                            <Edit className="w-4 h-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => deleteGeneratorMutation.mutate(gen.id)}
                            className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}

            {generators.length === 0 && (
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardContent className="p-12 text-center">
                  <Factory className="w-12 h-12 mx-auto mb-4 text-gray-600 opacity-50" />
                  <p className="text-gray-500">No generators configured yet</p>
                  <p className="text-sm text-gray-600 mt-2">
                    {resourceTypes.length === 0 ? "Create resource types first" : targets.length === 0 ? "Create targets first" : "Add generators to enable resource production"}
                  </p>
                </CardContent>
              </Card>
            )}
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}