import React, { useState } from 'react';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Target, Plus, Trash2, Save, X, AlertTriangle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function TargetForm({ 
  onSubmit, 
  onCancel, 
  editingTarget, 
  isProcessing,
  proxmoxServers,
  challenges 
}) {
  const [formData, setFormData] = useState(editingTarget || {
    name: '',
    description: '',
    proxmox_server_id: '',
    vm_id: '',
    ip_address: '',
    latitude: 0,
    longitude: 0,
    os_type: '',
    os_version: '',
    user_username: '',
    user_password: '',
    admin_username: 'root',
    admin_password: '',
    critical_infrastructure_sector: null,
    scored_services: [],
    service_integrity_flag: true,
    cve_links: [],
    cvss_score: 0,
    difficulty: 'easy',
    challenge_id: '',
    status: 'unknown',
    auto_start: false,
    auto_stop: false,
    notes: ''
  });

  const [newService, setNewService] = useState({
    name: '',
    port: '',
    protocol: 'tcp',
    is_scored: true,
    points: 10,
    check_interval: 300,
    current_status: 'unknown',
    last_check_timestamp: null
  });

  const [newCVE, setNewCVE] = useState('');

  const criticalInfrastructureSectors = [
    "Chemical", "Commercial Facilities", "Communications", "Critical Manufacturing",
    "Dams", "Defense Industrial Base", "Emergency Services", "Energy",
    "Financial Services", "Food and Agriculture", "Government Facilities",
    "Healthcare and Public Health", "Information Technology",
    "Nuclear Reactors, Materials, and Waste", "Transportation Systems",
    "Water and Wastewater Systems"
  ];

  const handleSubmit = (e) => {
    e.preventDefault();
    // Auto-calculate difficulty from CVSS score
    const difficulty = 
      formData.cvss_score >= 9.0 ? 'critical' :
      formData.cvss_score >= 7.0 ? 'hard' :
      formData.cvss_score >= 4.0 ? 'medium' : 'easy';
    
    onSubmit({ ...formData, difficulty });
  };

  const addService = () => {
    if (newService.name && newService.port) {
      setFormData({
        ...formData,
        scored_services: [
          ...formData.scored_services,
          { ...newService, port: parseInt(newService.port) }
        ]
      });
      setNewService({
        name: '',
        port: '',
        protocol: 'tcp',
        is_scored: true,
        points: 10,
        check_interval: 300,
        current_status: 'unknown',
        last_check_timestamp: null
      });
    }
  };

  const removeService = (index) => {
    setFormData({
      ...formData,
      scored_services: formData.scored_services.filter((_, i) => i !== index)
    });
  };

  const addCVE = () => {
    if (newCVE.trim()) {
      setFormData({
        ...formData,
        cve_links: [...formData.cve_links, newCVE.trim()]
      });
      setNewCVE('');
    }
  };

  const removeCVE = (index) => {
    setFormData({
      ...formData,
      cve_links: formData.cve_links.filter((_, i) => i !== index)
    });
  };

  const getDifficultyColor = () => {
    const score = formData.cvss_score;
    if (score >= 9.0) return 'text-red-400';
    if (score >= 7.0) return 'text-orange-400';
    if (score >= 4.0) return 'text-yellow-400';
    return 'text-green-400';
  };

  const getDifficultyLabel = () => {
    const score = formData.cvss_score;
    if (score >= 9.0) return 'Critical';
    if (score >= 7.0) return 'Hard';
    if (score >= 4.0) return 'Medium';
    return 'Easy';
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="text-green-400 flex items-center gap-2">
          <Target className="w-5 h-5" />
          {editingTarget ? 'Edit' : 'Add'} Target
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        <form onSubmit={handleSubmit} className="space-y-6">
          <Tabs defaultValue="basic" className="w-full">
            <TabsList className="grid w-full grid-cols-4 bg-gray-800 border border-green-500/20">
              <TabsTrigger value="basic" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Basic Info
              </TabsTrigger>
              <TabsTrigger value="credentials" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Credentials
              </TabsTrigger>
              <TabsTrigger value="services" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Services
              </TabsTrigger>
              <TabsTrigger value="security" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Security
              </TabsTrigger>
            </TabsList>

            {/* Basic Info Tab */}
            <TabsContent value="basic" className="space-y-4 mt-4">
              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="name" className="text-gray-300">Target Name *</Label>
                  <Input
                    id="name"
                    value={formData.name}
                    onChange={(e) => setFormData({...formData, name: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="web-server-01"
                    required
                  />
                </div>

                <div>
                  <Label htmlFor="vm_id" className="text-gray-300">VM ID (VMID) *</Label>
                  <Input
                    id="vm_id"
                    value={formData.vm_id}
                    onChange={(e) => setFormData({...formData, vm_id: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="100"
                    required
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="description" className="text-gray-300">Description</Label>
                <Textarea
                  id="description"
                  value={formData.description}
                  onChange={(e) => setFormData({...formData, description: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                  placeholder="Vulnerable web server with multiple attack vectors..."
                />
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="proxmox_server" className="text-gray-300">Proxmox Server *</Label>
                  <Select 
                    value={formData.proxmox_server_id} 
                    onValueChange={(v) => setFormData({...formData, proxmox_server_id: v})}
                  >
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue placeholder="Select server" />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20">
                      <SelectItem value={null} className="text-gray-200">No server selected</SelectItem>
                      {proxmoxServers?.map(server => (
                        <SelectItem key={server.id} value={server.id} className="text-gray-200">
                          {server.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                <div>
                  <Label htmlFor="ip_address" className="text-gray-300">IP Address</Label>
                  <Input
                    id="ip_address"
                    value={formData.ip_address}
                    onChange={(e) => setFormData({...formData, ip_address: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="192.168.1.100"
                  />
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="latitude" className="text-gray-300">Latitude</Label>
                  <Input
                    id="latitude"
                    type="number"
                    step="0.000001"
                    value={formData.latitude}
                    onChange={(e) => setFormData({...formData, latitude: parseFloat(e.target.value)})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="34.0522"
                  />
                </div>

                <div>
                  <Label htmlFor="longitude" className="text-gray-300">Longitude</Label>
                  <Input
                    id="longitude"
                    type="number"
                    step="0.000001"
                    value={formData.longitude}
                    onChange={(e) => setFormData({...formData, longitude: parseFloat(e.target.value)})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="-118.2437"
                  />
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="os_type" className="text-gray-300">Operating System</Label>
                  <Input
                    id="os_type"
                    value={formData.os_type}
                    onChange={(e) => setFormData({...formData, os_type: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="Ubuntu Server"
                  />
                </div>

                <div>
                  <Label htmlFor="os_version" className="text-gray-300">OS Version</Label>
                  <Input
                    id="os_version"
                    value={formData.os_version}
                    onChange={(e) => setFormData({...formData, os_version: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="22.04 LTS"
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="critical_infrastructure_sector" className="text-gray-300">Critical Infrastructure Sector</Label>
                <Select
                  value={formData.critical_infrastructure_sector}
                  onValueChange={(v) => setFormData({...formData, critical_infrastructure_sector: v})}
                >
                  <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue placeholder="Select a sector" />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-800 border-green-500/20">
                    <SelectItem value={null} className="text-gray-200">None</SelectItem>
                    {criticalInfrastructureSectors.map(sector => (
                      <SelectItem key={sector} value={sector} className="text-gray-200">
                        {sector}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <p className="text-xs text-gray-500 mt-1">Used for visual theming and categorization.</p>
              </div>

              <div>
                <Label htmlFor="challenge" className="text-gray-300">Associated Challenge</Label>
                <Select 
                  value={formData.challenge_id} 
                  onValueChange={(v) => setFormData({...formData, challenge_id: v})}
                >
                  <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue placeholder="No challenge assigned" />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-800 border-green-500/20">
                    <SelectItem value={null} className="text-gray-200">No challenge</SelectItem>
                    {challenges?.map(challenge => (
                      <SelectItem key={challenge.id} value={challenge.id} className="text-gray-200">
                        {challenge.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div>
                <Label htmlFor="notes" className="text-gray-300">Admin Notes</Label>
                <Textarea
                  id="notes"
                  value={formData.notes}
                  onChange={(e) => setFormData({...formData, notes: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                  placeholder="Internal notes for administrators..."
                />
              </div>
            </TabsContent>

            {/* Credentials Tab */}
            <TabsContent value="credentials" className="space-y-4 mt-4">
              <Alert className="bg-yellow-500/10 border-yellow-500/30">
                <AlertTriangle className="h-4 w-4 text-yellow-400" />
                <AlertDescription className="text-yellow-300 text-sm">
                  Store credentials securely. These will be used for automated health checks and scoring.
                </AlertDescription>
              </Alert>

              <div className="space-y-4 p-4 bg-gray-800/30 rounded-lg border border-green-500/10">
                <h3 className="text-green-400 font-semibold flex items-center gap-2">
                  👤 Regular User Credentials
                </h3>
                <div className="grid md:grid-cols-2 gap-4">
                  <div>
                    <Label htmlFor="user_username" className="text-gray-300">Username</Label>
                    <Input
                      id="user_username"
                      value={formData.user_username}
                      onChange={(e) => setFormData({...formData, user_username: e.target.value})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="ctfuser"
                    />
                  </div>
                  <div>
                    <Label htmlFor="user_password" className="text-gray-300">Password</Label>
                    <Input
                      id="user_password"
                      type="password"
                      value={formData.user_password}
                      onChange={(e) => setFormData({...formData, user_password: e.target.value})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="••••••••"
                    />
                  </div>
                </div>
              </div>

              <div className="space-y-4 p-4 bg-gray-800/30 rounded-lg border border-red-500/20">
                <h3 className="text-red-400 font-semibold flex items-center gap-2">
                  🔐 Admin/Root Credentials
                </h3>
                <div className="grid md:grid-cols-2 gap-4">
                  <div>
                    <Label htmlFor="admin_username" className="text-gray-300">Admin Username</Label>
                    <Input
                      id="admin_username"
                      value={formData.admin_username}
                      onChange={(e) => setFormData({...formData, admin_username: e.target.value})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="root"
                    />
                  </div>
                  <div>
                    <Label htmlFor="admin_password" className="text-gray-300">Admin Password</Label>
                    <Input
                      id="admin_password"
                      type="password"
                      value={formData.admin_password}
                      onChange={(e) => setFormData({...formData, admin_password: e.target.value})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="••••••••"
                    />
                  </div>
                </div>
              </div>
            </TabsContent>

            {/* Services Tab */}
            <TabsContent value="services" className="space-y-4 mt-4">
              <div className="space-y-4">
                <div className="flex justify-between items-center">
                  <h3 className="text-green-400 font-semibold">Scored Services</h3>
                  <Badge variant="outline" className="text-gray-400">
                    {formData.scored_services.length} services
                  </Badge>
                </div>

                {/* Add New Service */}
                <div className="p-4 bg-gray-800/30 rounded-lg border border-green-500/10 space-y-3">
                  <Label className="text-gray-300">Add New Service</Label>
                  <div className="grid grid-cols-12 gap-2">
                    <div className="col-span-3">
                      <Input
                        placeholder="Service name"
                        value={newService.name}
                        onChange={(e) => setNewService({...newService, name: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Input
                        type="number"
                        placeholder="Port"
                        value={newService.port}
                        onChange={(e) => setNewService({...newService, port: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Select 
                        value={newService.protocol} 
                        onValueChange={(v) => setNewService({...newService, protocol: v})}
                      >
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200 text-sm">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20">
                          <SelectItem value="tcp" className="text-gray-200">TCP</SelectItem>
                          <SelectItem value="udp" className="text-gray-200">UDP</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="col-span-2">
                      <Input
                        type="number"
                        placeholder="Points"
                        value={newService.points}
                        onChange={(e) => setNewService({...newService, points: parseInt(e.target.value)})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Input
                        type="number"
                        placeholder="Check (s)"
                        value={newService.check_interval}
                        onChange={(e) => setNewService({...newService, check_interval: parseInt(e.target.value)})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-1">
                      <Button
                        type="button"
                        onClick={addService}
                        size="sm"
                        className="w-full bg-green-600 hover:bg-green-700"
                      >
                        <Plus className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                  <p className="text-xs text-gray-500">
                    Services will be monitored for uptime and scored accordingly
                  </p>
                </div>

                {/* Services List */}
                <div className="space-y-2">
                  {formData.scored_services.map((service, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg border border-green-500/10"
                    >
                      <div className="flex items-center gap-4">
                        <Badge className="bg-blue-500/20 text-blue-400">
                          {service.name}
                        </Badge>
                        <span className="text-sm text-gray-400">
                          Port {service.port}/{service.protocol.toUpperCase()}
                        </span>
                        <Badge variant="outline" className="text-green-400 border-green-500/30">
                          {service.points} pts
                        </Badge>
                        <span className="text-xs text-gray-500">
                          Check every {service.check_interval}s
                        </span>
                        <Badge 
                          className={
                            service.current_status === 'green' ? 'bg-green-500/20 text-green-400' :
                            service.current_status === 'yellow' ? 'bg-yellow-500/20 text-yellow-400' :
                            service.current_status === 'red' ? 'bg-red-500/20 text-red-400' :
                            'bg-gray-500/20 text-gray-400'
                          }
                        >
                          {service.current_status}
                        </Badge>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeService(index)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ))}
                  {formData.scored_services.length === 0 && (
                    <p className="text-center text-gray-500 py-4">No services added yet</p>
                  )}
                </div>
              </div>
            </TabsContent>

            {/* Security Tab */}
            <TabsContent value="security" className="space-y-4 mt-4">
              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="cvss_score" className="text-gray-300">CVSS Score (0-10)</Label>
                  <Input
                    id="cvss_score"
                    type="number"
                    min="0"
                    max="10"
                    step="0.1"
                    value={formData.cvss_score}
                    onChange={(e) => setFormData({...formData, cvss_score: parseFloat(e.target.value)})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="5.5"
                  />
                  <p className="text-xs text-gray-500 mt-1">
                    Common Vulnerability Scoring System rating
                  </p>
                </div>

                <div>
                  <Label className="text-gray-300">Calculated Difficulty</Label>
                  <div className="mt-2">
                    <Badge className={`${getDifficultyColor()} text-lg px-4 py-2`}>
                      {getDifficultyLabel()} ({formData.cvss_score.toFixed(1)})
                    </Badge>
                  </div>
                  <p className="text-xs text-gray-500 mt-1">
                    Auto-calculated from CVSS score
                  </p>
                </div>
              </div>

              <div className="space-y-3">
                <Label className="text-gray-300">CVE Links</Label>
                <div className="flex gap-2">
                  <Input
                    placeholder="https://cve.mitre.org/cgi-bin/cvename.cgi?name=CVE-2024-1234"
                    value={newCVE}
                    onChange={(e) => setNewCVE(e.target.value)}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    onKeyPress={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        addCVE();
                      }
                    }}
                  />
                  <Button
                    type="button"
                    onClick={addCVE}
                    className="bg-green-600 hover:bg-green-700"
                  >
                    <Plus className="w-4 h-4" />
                  </Button>
                </div>

                <div className="space-y-2">
                  {formData.cve_links.map((cve, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-2 bg-gray-800/50 rounded border border-green-500/10"
                    >
                      <a
                        href={cve}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-sm text-cyan-400 hover:text-cyan-300 truncate flex-1"
                      >
                        {cve}
                      </a>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeCVE(index)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ))}
                  {formData.cve_links.length === 0 && (
                    <p className="text-center text-gray-500 py-2 text-sm">No CVE links added</p>
                  )}
                </div>
              </div>

              <Alert className="bg-cyan-500/10 border-cyan-500/30">
                <AlertDescription className="text-cyan-300 text-sm">
                  💡 Tip: CVSS scores help categorize difficulty automatically:
                  <ul className="mt-2 ml-4 space-y-1">
                    <li>0.0 - 3.9: Easy</li>
                    <li>4.0 - 6.9: Medium</li>
                    <li>7.0 - 8.9: Hard</li>
                    <li>9.0 - 10.0: Critical</li>
                  </ul>
                </AlertDescription>
              </Alert>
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
              {editingTarget ? 'Update' : 'Create'} Target
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}