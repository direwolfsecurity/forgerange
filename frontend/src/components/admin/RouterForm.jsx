import React, { useState } from 'react';
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { Network, Plus, Trash2, Save, X, MapPin, Wifi } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Switch } from "@/components/ui/switch";

export default function RouterForm({ onSubmit, onCancel, editingRouter, isProcessing }) {
  const [formData, setFormData] = useState(editingRouter || {
    name: '',
    description: '',
    ip_address: '',
    latitude: 0,
    longitude: 0,
    model: '',
    vendor: '',
    status: 'unknown',
    management_ip: '',
    admin_username: '',
    admin_password: '',
    snmp_enabled: false,
    snmp_version: 'v2c',
    snmp_community_string: '',
    snmp_v3_username: '',
    snmp_v3_auth_protocol: 'SHA',
    snmp_v3_auth_password: '',
    snmp_v3_priv_protocol: 'AES',
    snmp_v3_priv_password: '',
    snmp_port: 161,
    critical_infrastructure_sector: null,
    interfaces: [],
    routing_protocols: [],
    notes: ''
  });

  const [newInterface, setNewInterface] = useState({
    name: '',
    ip_address: '',
    subnet_mask: '',
    status: 'up',
    speed_mbps: 1000
  });

  const criticalInfrastructureSectors = [
    "Chemical", "Commercial Facilities", "Communications", "Critical Manufacturing",
    "Dams", "Defense Industrial Base", "Emergency Services", "Energy",
    "Financial Services", "Food and Agriculture", "Government Facilities",
    "Healthcare and Public Health", "Information Technology",
    "Nuclear Reactors, Materials, and Waste", "Transportation Systems",
    "Water and Wastewater Systems"
  ];

  const routingProtocols = ["static", "rip", "ospf", "bgp", "eigrp"];

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit(formData);
  };

  const addInterface = () => {
    if (newInterface.name && newInterface.ip_address) {
      setFormData({
        ...formData,
        interfaces: [...formData.interfaces, newInterface]
      });
      setNewInterface({
        name: '',
        ip_address: '',
        subnet_mask: '',
        status: 'up',
        speed_mbps: 1000
      });
    }
  };

  const removeInterface = (index) => {
    setFormData({
      ...formData,
      interfaces: formData.interfaces.filter((_, i) => i !== index)
    });
  };

  const toggleRoutingProtocol = (protocol) => {
    const protocols = formData.routing_protocols || [];
    if (protocols.includes(protocol)) {
      setFormData({
        ...formData,
        routing_protocols: protocols.filter(p => p !== protocol)
      });
    } else {
      setFormData({
        ...formData,
        routing_protocols: [...protocols, protocol]
      });
    }
  };

  return (
    <Card className="bg-gray-900/50 border-green-500/20">
      <CardHeader className="border-b border-green-500/10">
        <CardTitle className="text-green-400 flex items-center gap-2">
          <Network className="w-5 h-5" />
          {editingRouter ? 'Edit' : 'Add'} Router
        </CardTitle>
      </CardHeader>
      <CardContent className="p-6">
        <form onSubmit={handleSubmit} className="space-y-6">
          <Tabs defaultValue="basic" className="w-full">
            <TabsList className="grid w-full grid-cols-4 bg-gray-800 border border-green-500/20">
              <TabsTrigger value="basic" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Basic Info
              </TabsTrigger>
              <TabsTrigger value="snmp" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                SNMP
              </TabsTrigger>
              <TabsTrigger value="interfaces" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Interfaces
              </TabsTrigger>
              <TabsTrigger value="routing" className="data-[state=active]:bg-green-500/20 data-[state=active]:text-green-400">
                Routing
              </TabsTrigger>
            </TabsList>

            {/* Basic Info Tab */}
            <TabsContent value="basic" className="space-y-4 mt-4">
              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="name" className="text-gray-300">Router Name *</Label>
                  <Input
                    id="name"
                    value={formData.name}
                    onChange={(e) => setFormData({...formData, name: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="core-router-01"
                    required
                  />
                </div>

                <div>
                  <Label htmlFor="ip_address" className="text-gray-300">IP Address *</Label>
                  <Input
                    id="ip_address"
                    value={formData.ip_address}
                    onChange={(e) => setFormData({...formData, ip_address: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="192.168.1.1"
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
                  placeholder="Core router for datacenter network..."
                />
              </div>

              <div className="p-4 bg-gray-800/30 rounded-lg border border-cyan-500/20">
                <Label className="text-cyan-400 flex items-center gap-2 mb-3">
                  <MapPin className="w-4 h-4" />
                  Geographical Location
                </Label>
                <div className="grid md:grid-cols-2 gap-4">
                  <div>
                    <Label htmlFor="latitude" className="text-gray-300 text-sm">Latitude</Label>
                    <Input
                      id="latitude"
                      type="number"
                      step="0.000001"
                      value={formData.latitude}
                      onChange={(e) => setFormData({...formData, latitude: parseFloat(e.target.value) || 0})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="34.0522"
                    />
                  </div>

                  <div>
                    <Label htmlFor="longitude" className="text-gray-300 text-sm">Longitude</Label>
                    <Input
                      id="longitude"
                      type="number"
                      step="0.000001"
                      value={formData.longitude}
                      onChange={(e) => setFormData({...formData, longitude: parseFloat(e.target.value) || 0})}
                      className="bg-gray-800 border-green-500/20 text-gray-200"
                      placeholder="-118.2437"
                    />
                  </div>
                </div>
                <p className="text-xs text-gray-500 mt-2">
                  Used for visualization on maps and network topology diagrams
                </p>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="vendor" className="text-gray-300">Vendor</Label>
                  <Input
                    id="vendor"
                    value={formData.vendor}
                    onChange={(e) => setFormData({...formData, vendor: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="Cisco, Juniper, MikroTik, etc."
                  />
                </div>

                <div>
                  <Label htmlFor="model" className="text-gray-300">Model</Label>
                  <Input
                    id="model"
                    value={formData.model}
                    onChange={(e) => setFormData({...formData, model: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="ISR 4451, MX-204, etc."
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="critical_infrastructure_sector" className="text-gray-300">Critical Infrastructure Sector</Label>
                <Select
                  value={formData.critical_infrastructure_sector || ""}
                  onValueChange={(v) => setFormData({...formData, critical_infrastructure_sector: v || null})}
                >
                  <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                    <SelectValue placeholder="Select a sector (optional)" />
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
                <p className="text-xs text-gray-500 mt-1">
                  Assigns themed icons and visual styling for this router
                </p>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="management_ip" className="text-gray-300">Management IP</Label>
                  <Input
                    id="management_ip"
                    value={formData.management_ip}
                    onChange={(e) => setFormData({...formData, management_ip: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="10.0.0.1"
                  />
                </div>

                <div>
                  <Label htmlFor="status" className="text-gray-300">Status</Label>
                  <Select
                    value={formData.status}
                    onValueChange={(v) => setFormData({...formData, status: v})}
                  >
                    <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="bg-gray-800 border-green-500/20">
                      <SelectItem value="online" className="text-gray-200">Online</SelectItem>
                      <SelectItem value="offline" className="text-gray-200">Offline</SelectItem>
                      <SelectItem value="degraded" className="text-gray-200">Degraded</SelectItem>
                      <SelectItem value="unknown" className="text-gray-200">Unknown</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div>
                  <Label htmlFor="admin_username" className="text-gray-300">Admin Username</Label>
                  <Input
                    id="admin_username"
                    value={formData.admin_username}
                    onChange={(e) => setFormData({...formData, admin_username: e.target.value})}
                    className="bg-gray-800 border-green-500/20 text-gray-200"
                    placeholder="admin"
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

              <div>
                <Label htmlFor="notes" className="text-gray-300">Admin Notes</Label>
                <Textarea
                  id="notes"
                  value={formData.notes}
                  onChange={(e) => setFormData({...formData, notes: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200 h-20"
                  placeholder="Internal notes..."
                />
              </div>
            </TabsContent>

            {/* SNMP Tab */}
            <TabsContent value="snmp" className="space-y-4 mt-4">
              <div className="p-4 bg-cyan-500/10 rounded-lg border border-cyan-500/20">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <Label className="text-cyan-400 flex items-center gap-2">
                      <Wifi className="w-4 h-4" />
                      SNMP Configuration
                    </Label>
                    <p className="text-xs text-gray-500 mt-1">
                      Simple Network Management Protocol for monitoring
                    </p>
                  </div>
                  <Switch
                    checked={formData.snmp_enabled}
                    onCheckedChange={(checked) => setFormData({...formData, snmp_enabled: checked})}
                  />
                </div>
              </div>

              {formData.snmp_enabled && (
                <>
                  <div className="grid md:grid-cols-2 gap-4">
                    <div>
                      <Label htmlFor="snmp_version" className="text-gray-300">SNMP Version</Label>
                      <Select
                        value={formData.snmp_version}
                        onValueChange={(v) => setFormData({...formData, snmp_version: v})}
                      >
                        <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent className="bg-gray-800 border-green-500/20">
                          <SelectItem value="v1" className="text-gray-200">SNMPv1</SelectItem>
                          <SelectItem value="v2c" className="text-gray-200">SNMPv2c</SelectItem>
                          <SelectItem value="v3" className="text-gray-200">SNMPv3 (Secure)</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    <div>
                      <Label htmlFor="snmp_port" className="text-gray-300">SNMP Port</Label>
                      <Input
                        id="snmp_port"
                        type="number"
                        value={formData.snmp_port}
                        onChange={(e) => setFormData({...formData, snmp_port: parseInt(e.target.value) || 161})}
                        className="bg-gray-800 border-green-500/20 text-gray-200"
                        placeholder="161"
                      />
                    </div>
                  </div>

                  {(formData.snmp_version === 'v1' || formData.snmp_version === 'v2c') && (
                    <div>
                      <Label htmlFor="snmp_community_string" className="text-gray-300">Community String</Label>
                      <Input
                        id="snmp_community_string"
                        type="password"
                        value={formData.snmp_community_string}
                        onChange={(e) => setFormData({...formData, snmp_community_string: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200"
                        placeholder="public / private"
                      />
                      <p className="text-xs text-yellow-500 mt-1">
                        ⚠️ Community strings are transmitted in cleartext. Consider using SNMPv3 for production.
                      </p>
                    </div>
                  )}

                  {formData.snmp_version === 'v3' && (
                    <div className="space-y-4 p-4 bg-gray-800/30 rounded-lg border border-green-500/10">
                      <h4 className="text-green-400 font-semibold">SNMPv3 Security Settings</h4>
                      
                      <div>
                        <Label htmlFor="snmp_v3_username" className="text-gray-300">Username</Label>
                        <Input
                          id="snmp_v3_username"
                          value={formData.snmp_v3_username}
                          onChange={(e) => setFormData({...formData, snmp_v3_username: e.target.value})}
                          className="bg-gray-800 border-green-500/20 text-gray-200"
                          placeholder="snmpuser"
                        />
                      </div>

                      <div className="grid md:grid-cols-2 gap-4">
                        <div>
                          <Label htmlFor="snmp_v3_auth_protocol" className="text-gray-300">Auth Protocol</Label>
                          <Select
                            value={formData.snmp_v3_auth_protocol}
                            onValueChange={(v) => setFormData({...formData, snmp_v3_auth_protocol: v})}
                          >
                            <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent className="bg-gray-800 border-green-500/20">
                              <SelectItem value="MD5" className="text-gray-200">MD5</SelectItem>
                              <SelectItem value="SHA" className="text-gray-200">SHA</SelectItem>
                              <SelectItem value="SHA-224" className="text-gray-200">SHA-224</SelectItem>
                              <SelectItem value="SHA-256" className="text-gray-200">SHA-256</SelectItem>
                              <SelectItem value="SHA-384" className="text-gray-200">SHA-384</SelectItem>
                              <SelectItem value="SHA-512" className="text-gray-200">SHA-512</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>

                        <div>
                          <Label htmlFor="snmp_v3_auth_password" className="text-gray-300">Auth Password</Label>
                          <Input
                            id="snmp_v3_auth_password"
                            type="password"
                            value={formData.snmp_v3_auth_password}
                            onChange={(e) => setFormData({...formData, snmp_v3_auth_password: e.target.value})}
                            className="bg-gray-800 border-green-500/20 text-gray-200"
                            placeholder="••••••••"
                          />
                        </div>
                      </div>

                      <div className="grid md:grid-cols-2 gap-4">
                        <div>
                          <Label htmlFor="snmp_v3_priv_protocol" className="text-gray-300">Privacy Protocol</Label>
                          <Select
                            value={formData.snmp_v3_priv_protocol}
                            onValueChange={(v) => setFormData({...formData, snmp_v3_priv_protocol: v})}
                          >
                            <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent className="bg-gray-800 border-green-500/20">
                              <SelectItem value="DES" className="text-gray-200">DES</SelectItem>
                              <SelectItem value="AES" className="text-gray-200">AES</SelectItem>
                              <SelectItem value="AES-192" className="text-gray-200">AES-192</SelectItem>
                              <SelectItem value="AES-256" className="text-gray-200">AES-256</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>

                        <div>
                          <Label htmlFor="snmp_v3_priv_password" className="text-gray-300">Privacy Password</Label>
                          <Input
                            id="snmp_v3_priv_password"
                            type="password"
                            value={formData.snmp_v3_priv_password}
                            onChange={(e) => setFormData({...formData, snmp_v3_priv_password: e.target.value})}
                            className="bg-gray-800 border-green-500/20 text-gray-200"
                            placeholder="••••••••"
                          />
                        </div>
                      </div>
                    </div>
                  )}
                </>
              )}

              {!formData.snmp_enabled && (
                <div className="text-center py-8 text-gray-500">
                  <Wifi className="w-12 h-12 mx-auto mb-4 opacity-50" />
                  <p>SNMP is disabled for this router</p>
                  <p className="text-sm mt-2">Enable SNMP to configure monitoring settings</p>
                </div>
              )}
            </TabsContent>

            {/* Interfaces Tab */}
            <TabsContent value="interfaces" className="space-y-4 mt-4">
              <div className="space-y-4">
                <div className="flex justify-between items-center">
                  <h3 className="text-green-400 font-semibold">Network Interfaces</h3>
                  <Badge variant="outline" className="text-gray-400">
                    {formData.interfaces.length} interfaces
                  </Badge>
                </div>

                <div className="p-4 bg-gray-800/30 rounded-lg border border-green-500/10 space-y-3">
                  <Label className="text-gray-300">Add New Interface</Label>
                  <div className="grid grid-cols-12 gap-2">
                    <div className="col-span-3">
                      <Input
                        placeholder="Interface name"
                        value={newInterface.name}
                        onChange={(e) => setNewInterface({...newInterface, name: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-3">
                      <Input
                        placeholder="IP address"
                        value={newInterface.ip_address}
                        onChange={(e) => setNewInterface({...newInterface, ip_address: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Input
                        placeholder="Subnet mask"
                        value={newInterface.subnet_mask}
                        onChange={(e) => setNewInterface({...newInterface, subnet_mask: e.target.value})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Input
                        type="number"
                        placeholder="Speed (Mbps)"
                        value={newInterface.speed_mbps}
                        onChange={(e) => setNewInterface({...newInterface, speed_mbps: parseInt(e.target.value) || 1000})}
                        className="bg-gray-800 border-green-500/20 text-gray-200 text-sm"
                      />
                    </div>
                    <div className="col-span-2">
                      <Button
                        type="button"
                        onClick={addInterface}
                        size="sm"
                        className="w-full bg-green-600 hover:bg-green-700"
                      >
                        <Plus className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  {formData.interfaces.map((iface, index) => (
                    <div
                      key={index}
                      className="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg border border-green-500/10"
                    >
                      <div className="flex items-center gap-4 flex-wrap">
                        <Badge className="bg-cyan-500/20 text-cyan-400">
                          {iface.name}
                        </Badge>
                        <span className="text-sm text-gray-400">
                          {iface.ip_address} {iface.subnet_mask && `/ ${iface.subnet_mask}`}
                        </span>
                        <Badge variant="outline" className="text-xs">
                          {iface.speed_mbps} Mbps
                        </Badge>
                        <Badge className={
                          iface.status === 'up' ? 'bg-green-500/20 text-green-400' :
                          iface.status === 'down' ? 'bg-red-500/20 text-red-400' :
                          'bg-yellow-500/20 text-yellow-400'
                        }>
                          {iface.status}
                        </Badge>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeInterface(index)}
                        className="text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ))}
                  {formData.interfaces.length === 0 && (
                    <p className="text-center text-gray-500 py-4">No interfaces configured</p>
                  )}
                </div>
              </div>
            </TabsContent>

            {/* Routing Tab */}
            <TabsContent value="routing" className="space-y-4 mt-4">
              <div>
                <h3 className="text-green-400 font-semibold mb-3">Routing Protocols</h3>
                <p className="text-sm text-gray-500 mb-4">
                  Select all routing protocols configured on this router
                </p>
                <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                  {routingProtocols.map(protocol => (
                    <Button
                      key={protocol}
                      type="button"
                      variant="outline"
                      className={`${
                        formData.routing_protocols?.includes(protocol)
                          ? 'bg-green-500/20 border-green-500/40 text-green-400'
                          : 'border-gray-600 text-gray-400 hover:border-green-500/30'
                      }`}
                      onClick={() => toggleRoutingProtocol(protocol)}
                    >
                      {protocol.toUpperCase()}
                    </Button>
                  ))}
                </div>
                
                {formData.routing_protocols.length > 0 && (
                  <div className="mt-4 p-4 bg-green-500/10 rounded-lg border border-green-500/20">
                    <p className="text-sm text-green-400">
                      <strong>Selected:</strong> {formData.routing_protocols.join(', ').toUpperCase()}
                    </p>
                  </div>
                )}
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
              {editingRouter ? 'Update' : 'Create'} Router
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}