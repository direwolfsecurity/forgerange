import React, { useState } from "react";
//import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { Building, Plus, Edit, Trash2, Users, Shield } from "lucide-react";
import { useToast } from "@/components/ui/use-toast";

export default function OrganizationManager() {
  const [editingOrg, setEditingOrg] = useState(null);
  const [formData, setFormData] = useState({
    name: '',
    logo_url: '',
    contact_person_name: '',
    contact_person_email: '',
    description: '',
    website: '',
    is_active: true
  });
  
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const { data: organizations = [] } = useQuery({
    queryKey: ['organizations'],
    queryFn: () => base44.entities.Organization.list(),
  });

  const { data: teams = [] } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list(),
  });

  const { data: users = [] } = useQuery({
    queryKey: ['users'],
    queryFn: () => base44.entities.User.list(),
  });

  const createOrgMutation = useMutation({
    mutationFn: (data) => base44.entities.Organization.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['organizations']);
      resetForm();
      toast({ title: "Organization created successfully" });
    },
  });

  const updateOrgMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Organization.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['organizations']);
      resetForm();
      toast({ title: "Organization updated successfully" });
    },
  });

  const deleteOrgMutation = useMutation({
    mutationFn: (id) => base44.entities.Organization.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['organizations']);
      toast({ title: "Organization deleted successfully" });
    },
  });

  const resetForm = () => {
    setEditingOrg(null);
    setFormData({
      name: '',
      logo_url: '',
      contact_person_name: '',
      contact_person_email: '',
      description: '',
      website: '',
      is_active: true
    });
  };

  const handleEdit = (org) => {
    setEditingOrg(org);
    setFormData(org);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (editingOrg) {
      updateOrgMutation.mutate({ id: editingOrg.id, data: formData });
    } else {
      createOrgMutation.mutate(formData);
    }
  };

  const getOrgTeamCount = (orgId) => teams.filter(t => t.organization_id === orgId).length;
  const getOrgUserCount = (orgId) => users.filter(u => u.organization_id === orgId).length;
  const getOrgLeaders = (orgId) => users.filter(u => u.organization_id === orgId && u.user_role === 'org_leader');

  return (
    <div className="space-y-6">
      {/* Form */}
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <CardTitle className="text-green-400 flex items-center gap-2">
            <Building className="w-5 h-5" />
            {editingOrg ? 'Edit Organization' : 'Create Organization'}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <Label className="text-gray-300">Organization Name *</Label>
                <Input
                  value={formData.name}
                  onChange={(e) => setFormData({...formData, name: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  required
                />
              </div>
              <div>
                <Label className="text-gray-300">Logo URL</Label>
                <Input
                  value={formData.logo_url}
                  onChange={(e) => setFormData({...formData, logo_url: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  placeholder="https://..."
                />
              </div>
            </div>

            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <Label className="text-gray-300">Contact Person Name</Label>
                <Input
                  value={formData.contact_person_name}
                  onChange={(e) => setFormData({...formData, contact_person_name: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                />
              </div>
              <div>
                <Label className="text-gray-300">Contact Email *</Label>
                <Input
                  type="email"
                  value={formData.contact_person_email}
                  onChange={(e) => setFormData({...formData, contact_person_email: e.target.value})}
                  className="bg-gray-800 border-green-500/20 text-gray-200"
                  required
                />
              </div>
            </div>

            <div>
              <Label className="text-gray-300">Website</Label>
              <Input
                value={formData.website}
                onChange={(e) => setFormData({...formData, website: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="https://..."
              />
            </div>

            <div>
              <Label className="text-gray-300">Description</Label>
              <Textarea
                value={formData.description}
                onChange={(e) => setFormData({...formData, description: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                rows={3}
              />
            </div>

            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="is_active"
                checked={formData.is_active}
                onChange={(e) => setFormData({...formData, is_active: e.target.checked})}
                className="rounded"
              />
              <Label htmlFor="is_active" className="text-gray-300">Active</Label>
            </div>

            <div className="flex gap-3">
              <Button type="submit" className="bg-green-600 hover:bg-green-700">
                {editingOrg ? 'Update' : 'Create'} Organization
              </Button>
              {editingOrg && (
                <Button type="button" variant="outline" onClick={resetForm}>
                  Cancel
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Organizations List */}
      <div className="grid gap-4">
        {organizations.map((org) => {
          const teamCount = getOrgTeamCount(org.id);
          const userCount = getOrgUserCount(org.id);
          const leaders = getOrgLeaders(org.id);

          return (
            <Card key={org.id} className="bg-gray-900/50 border-green-500/20">
              <CardContent className="p-6">
                <div className="flex justify-between items-start">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      {org.logo_url ? (
                        <img src={org.logo_url} alt={org.name} className="w-10 h-10 rounded" />
                      ) : (
                        <div className="w-10 h-10 bg-green-500/20 rounded flex items-center justify-center">
                          <Building className="w-6 h-6 text-green-400" />
                        </div>
                      )}
                      <div>
                        <h3 className="font-bold text-xl text-gray-200">{org.name}</h3>
                        {!org.is_active && (
                          <Badge variant="outline" className="text-red-400 border-red-500/30">
                            Inactive
                          </Badge>
                        )}
                      </div>
                    </div>

                    {org.description && (
                      <p className="text-sm text-gray-400 mb-3">{org.description}</p>
                    )}

                    <div className="grid md:grid-cols-2 gap-4 mb-3">
                      <div className="space-y-1 text-sm">
                        <div className="flex justify-between">
                          <span className="text-gray-500">Contact:</span>
                          <span className="text-gray-300">{org.contact_person_name || 'N/A'}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-gray-500">Email:</span>
                          <span className="text-gray-300">{org.contact_person_email}</span>
                        </div>
                        {org.website && (
                          <div className="flex justify-between">
                            <span className="text-gray-500">Website:</span>
                            <a href={org.website} target="_blank" rel="noopener noreferrer" 
                               className="text-green-400 hover:underline">
                              Link
                            </a>
                          </div>
                        )}
                      </div>

                      <div className="space-y-2">
                        <div className="flex items-center gap-2">
                          <Users className="w-4 h-4 text-gray-500" />
                          <span className="text-sm text-gray-400">
                            {teamCount} teams, {userCount} users
                          </span>
                        </div>
                        {leaders.length > 0 && (
                          <div className="flex items-start gap-2">
                            <Shield className="w-4 h-4 text-green-500 mt-0.5" />
                            <div className="text-sm">
                              <p className="text-gray-500">Org Leaders:</p>
                              {leaders.map(l => (
                                <p key={l.id} className="text-gray-300">
                                  {l.display_name || l.full_name || l.email}
                                </p>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex gap-2 ml-4">
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => handleEdit(org)}
                      className="border-green-500/30"
                    >
                      <Edit className="w-4 h-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => {
                        if (confirm(`Delete ${org.name}? This will not delete associated teams/users.`)) {
                          deleteOrgMutation.mutate(org.id);
                        }
                      }}
                      className="border-red-500/30 text-red-400"
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {organizations.length === 0 && (
        <Card className="bg-gray-900/50 border-green-500/20">
          <CardContent className="p-12 text-center">
            <Building className="w-12 h-12 mx-auto mb-4 text-gray-600" />
            <p className="text-gray-500">No organizations yet</p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
