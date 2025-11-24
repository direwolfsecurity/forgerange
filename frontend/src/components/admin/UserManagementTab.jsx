import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { UserPlus, Edit, Trash2, Mail, Shield, Users as UsersIcon } from "lucide-react";
import { motion } from "framer-motion";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";

export default function UserManagementTab({ 
  users, 
  teams, 
  onInviteUser,
  onUpdateUser,
  onDeleteUser,
  isProcessing 
}) {
  const [showInviteDialog, setShowInviteDialog] = useState(false);
  const [showEditDialog, setShowEditDialog] = useState(false);
  const [editingUser, setEditingUser] = useState(null);
  const [inviteForm, setInviteForm] = useState({
    email: '',
    full_name: '',
    display_name: '',
    role: 'user',
    team_id: ''
  });
  const [editForm, setEditForm] = useState({
    display_name: '',
    role: 'user',
    team_id: ''
  });

  const handleInvite = (e) => {
    e.preventDefault();
    onInviteUser(inviteForm);
    setInviteForm({
      email: '',
      full_name: '',
      display_name: '',
      role: 'user',
      team_id: ''
    });
    setShowInviteDialog(false);
  };

  const handleEdit = (user) => {
    setEditingUser(user);
    setEditForm({
      display_name: user.display_name || '',
      role: user.role || 'user',
      team_id: user.team_id || ''
    });
    setShowEditDialog(true);
  };

  const handleUpdate = (e) => {
    e.preventDefault();
    onUpdateUser(editingUser.id, editForm);
    setShowEditDialog(false);
    setEditingUser(null);
  };

  const getTeamName = (teamId) => {
    const team = teams.find(t => t.id === teamId);
    return team ? team.name : 'No team';
  };

  return (
    <>
      <Card className="bg-gray-900/50 border-green-500/20">
        <CardHeader>
          <div className="flex justify-between items-center">
            <CardTitle className="text-green-400 flex items-center gap-2">
              <UsersIcon className="w-5 h-5" />
              User Management
            </CardTitle>
            <Button
              onClick={() => setShowInviteDialog(true)}
              className="bg-green-600 hover:bg-green-700"
            >
              <UserPlus className="w-4 h-4 mr-2" />
              Invite User
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {users.map((user, index) => (
              <motion.div
                key={user.id}
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: index * 0.05 }}
                className="flex flex-col md:flex-row md:items-center justify-between p-4 bg-gray-800/50 rounded-lg border border-green-500/10 hover:border-green-500/20 transition-all gap-4"
              >
                <div className="flex-1">
                  <div className="flex items-center gap-3 mb-2">
                    <h3 className="font-bold text-gray-200">
                      {user.display_name || user.full_name || 'No name set'}
                    </h3>
                    {user.role === 'admin' && (
                      <Badge className="bg-purple-500/20 text-purple-400 border-purple-500/30">
                        <Shield className="w-3 h-3 mr-1" />
                        Admin
                      </Badge>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2 text-sm text-gray-400">
                    <div className="flex items-center gap-1">
                      <Mail className="w-3 h-3" />
                      <span>{user.email}</span>
                    </div>
                    {user.team_id && (
                      <Badge variant="outline" className="bg-blue-500/10 text-blue-400 border-blue-500/30">
                        {getTeamName(user.team_id)}
                      </Badge>
                    )}
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="icon"
                    onClick={() => handleEdit(user)}
                    className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                  >
                    <Edit className="w-4 h-4" />
                  </Button>
                  <Button
                    variant="outline"
                    size="icon"
                    onClick={() => onDeleteUser(user.id)}
                    className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                    disabled={user.role === 'admin'}
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                </div>
              </motion.div>
            ))}
          </div>

          {users.length === 0 && (
            <div className="text-center py-8">
              <p className="text-gray-500">No users yet. Invite your first user!</p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Invite User Dialog */}
      <Dialog open={showInviteDialog} onOpenChange={setShowInviteDialog}>
        <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200">
          <DialogHeader>
            <DialogTitle className="text-green-400 flex items-center gap-2">
              <UserPlus className="w-5 h-5" />
              Invite New User
            </DialogTitle>
          </DialogHeader>
          
          <Alert className="bg-cyan-500/10 border-cyan-500/30">
            <Mail className="h-4 w-4 text-cyan-400" />
            <AlertDescription className="text-cyan-300 text-sm">
              An invitation email will be sent to the user with login instructions.
            </AlertDescription>
          </Alert>

          <form onSubmit={handleInvite} className="space-y-4">
            <div>
              <Label htmlFor="email" className="text-gray-300">Email *</Label>
              <Input
                id="email"
                type="email"
                value={inviteForm.email}
                onChange={(e) => setInviteForm({...inviteForm, email: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="user@example.com"
                required
              />
            </div>

            <div>
              <Label htmlFor="full_name" className="text-gray-300">Full Name *</Label>
              <Input
                id="full_name"
                value={inviteForm.full_name}
                onChange={(e) => setInviteForm({...inviteForm, full_name: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="John Doe"
                required
              />
            </div>

            <div>
              <Label htmlFor="display_name" className="text-gray-300">Display Name (Optional)</Label>
              <Input
                id="display_name"
                value={inviteForm.display_name}
                onChange={(e) => setInviteForm({...inviteForm, display_name: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="Hacker123"
              />
              <p className="text-xs text-gray-500 mt-1">This will be shown on the leaderboard</p>
            </div>

            <div>
              <Label htmlFor="role" className="text-gray-300">Role</Label>
              <Select value={inviteForm.role} onValueChange={(v) => setInviteForm({...inviteForm, role: v})}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectItem value="user" className="text-gray-200">User</SelectItem>
                  <SelectItem value="admin" className="text-gray-200">Admin</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="team" className="text-gray-300">Assign to Team (Optional)</Label>
              <Select value={inviteForm.team_id} onValueChange={(v) => setInviteForm({...inviteForm, team_id: v})}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue placeholder="No team" />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectItem value={null} className="text-gray-200">No team</SelectItem>
                  {teams.map(team => (
                    <SelectItem key={team.id} value={team.id} className="text-gray-200">
                      {team.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setShowInviteDialog(false)}
                className="border-gray-600"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-green-600 hover:bg-green-700"
                disabled={isProcessing}
              >
                Send Invitation
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit User Dialog */}
      <Dialog open={showEditDialog} onOpenChange={setShowEditDialog}>
        <DialogContent className="bg-gray-900 border-green-500/20 text-gray-200">
          <DialogHeader>
            <DialogTitle className="text-green-400 flex items-center gap-2">
              <Edit className="w-5 h-5" />
              Edit User
            </DialogTitle>
          </DialogHeader>

          <form onSubmit={handleUpdate} className="space-y-4">
            <div>
              <Label className="text-gray-300">Email</Label>
              <Input
                value={editingUser?.email || ''}
                disabled
                className="bg-gray-800 border-green-500/20 text-gray-400"
              />
              <p className="text-xs text-gray-500 mt-1">Email cannot be changed</p>
            </div>

            <div>
              <Label htmlFor="edit_display_name" className="text-gray-300">Display Name</Label>
              <Input
                id="edit_display_name"
                value={editForm.display_name}
                onChange={(e) => setEditForm({...editForm, display_name: e.target.value})}
                className="bg-gray-800 border-green-500/20 text-gray-200"
                placeholder="Hacker123"
              />
            </div>

            <div>
              <Label htmlFor="edit_role" className="text-gray-300">Role</Label>
              <Select value={editForm.role} onValueChange={(v) => setEditForm({...editForm, role: v})}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectItem value="user" className="text-gray-200">User</SelectItem>
                  <SelectItem value="admin" className="text-gray-200">Admin</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="edit_team" className="text-gray-300">Team Assignment</Label>
              <Select value={editForm.team_id} onValueChange={(v) => setEditForm({...editForm, team_id: v})}>
                <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectValue placeholder="No team" />
                </SelectTrigger>
                <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                  <SelectItem value={null} className="text-gray-200">No team</SelectItem>
                  {teams.map(team => (
                    <SelectItem key={team.id} value={team.id} className="text-gray-200">
                      {team.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setShowEditDialog(false)}
                className="border-gray-600"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-green-600 hover:bg-green-700"
                disabled={isProcessing}
              >
                Update User
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}