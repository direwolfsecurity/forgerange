import React, { useState, useEffect } from "react";
// import { base44 } from "@/api/base44Client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Plus, Trash2, Edit, Target as TargetIcon, Users as UsersIcon, UserCog, Server, HardDrive, Calendar, Trophy, Network, BookOpen, Dumbbell, Zap, Factory, Building, ChevronRight, Home } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useToast } from "@/components/ui/use-toast";
import UserManagementTab from "../components/admin/UserManagementTab";
import ProxmoxServerForm from "../components/admin/ProxmoxServerForm";
import VMSelector from "../components/admin/VMSelector";
import TargetsList from "../components/admin/TargetsList";
import TargetForm from "../components/admin/TargetForm";
import LeagueSeasonManager from "../components/admin/LeagueSeasonManager";
import EventForm from "../components/admin/EventForm";
import CourseManager from "../components/admin/CourseManager";
import LearningModuleManager from "../components/admin/LearningModuleManager";
import PuzzleChainManager from "../components/admin/PuzzleChainManager";
import ResourceManager from "../components/admin/ResourceManager";
import ResourceEngine from "../components/admin/ResourceEngine";
import OrganizationManager from "../components/admin/OrganizationManager"; // New import
import { motion } from "framer-motion";

// RouterForm component
function RouterForm({ onSubmit, onCancel, editingRouter, isProcessing }) {
  const [formData, setFormData] = useState({
    name: editingRouter?.name || "",
    ip_address: editingRouter?.ip_address || "",
    username: editingRouter?.username || "",
    password: editingRouter?.password || "",
    vendor: editingRouter?.vendor || "",
    model: editingRouter?.model || "",
    status: editingRouter?.status || "online",
    interfaces: editingRouter?.interfaces?.join('\n') || "",
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    const dataToSend = {
      ...formData,
      interfaces: formData.interfaces.split('\n').map(s => s.trim()).filter(s => s !== ''),
    };
    onSubmit(dataToSend);
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 20 }}
      className="bg-gray-900/50 border-green-500/20 p-6 rounded-lg shadow-lg"
    >
      <h2 className="text-2xl font-bold text-green-400 mb-4">
        {editingRouter ? "Edit Router" : "Add New Router"}
      </h2>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <Label htmlFor="name" className="text-gray-300">Router Name</Label>
            <Input
              id="name"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              required
            />
          </div>
          <div>
            <Label htmlFor="ip_address" className="text-gray-300">IP Address</Label>
            <Input
              id="ip_address"
              value={formData.ip_address}
              onChange={(e) => setFormData({ ...formData, ip_address: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              required
            />
          </div>
        </div>

        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <Label htmlFor="username" className="text-gray-300">Username</Label>
            <Input
              id="username"
              value={formData.username}
              onChange={(e) => setFormData({ ...formData, username: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              required
            />
          </div>
          <div>
            <Label htmlFor="password" className="text-gray-300">Password</Label>
            <Input
              id="password"
              type="password"
              value={formData.password}
              onChange={(e) => setFormData({ ...formData, password: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
              placeholder={editingRouter ? "Leave blank to keep existing password" : ""}
              required={!editingRouter}
            />
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-4">
          <div>
            <Label htmlFor="vendor" className="text-gray-300">Vendor</Label>
            <Input
              id="vendor"
              value={formData.vendor}
              onChange={(e) => setFormData({ ...formData, vendor: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
          </div>
          <div>
            <Label htmlFor="model" className="text-gray-300">Model</Label>
            <Input
              id="model"
              value={formData.model}
              onChange={(e) => setFormData({ ...formData, model: e.target.value })}
              className="bg-gray-800 border-green-500/20 text-gray-200"
            />
          </div>
          <div>
            <Label htmlFor="status" className="text-gray-300">Status</Label>
            <Select value={formData.status} onValueChange={(v) => setFormData({ ...formData, status: v })}>
              <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                <SelectItem value="online" className="text-gray-200">Online</SelectItem>
                <SelectItem value="offline" className="text-gray-200">Offline</SelectItem>
                <SelectItem value="degraded" className="text-gray-200">Degraded</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        <div>
          <Label htmlFor="interfaces" className="text-gray-300">Interfaces (one per line)</Label>
          <Textarea
            id="interfaces"
            value={formData.interfaces}
            onChange={(e) => setFormData({ ...formData, interfaces: e.target.value })}
            className="bg-gray-800 border-green-500/20 text-gray-200 h-24"
            placeholder="eth0&#10;eth1&#10;vlan10"
          />
        </div>

        <div className="flex gap-3">
          <Button type="submit" className="bg-green-600 hover:bg-green-700" disabled={isProcessing}>
            {isProcessing ? "Saving..." : (editingRouter ? "Update Router" : "Create Router")}
          </Button>
          <Button type="button" variant="outline" onClick={onCancel} className="border-gray-600">
            Cancel
          </Button>
        </div>
      </form>
    </motion.div>
  );
}

export default function Admin() {
  const [showChallengeForm, setShowChallengeForm] = useState(false);
  const [editingChallenge, setEditingChallenge] = useState(null);
  const [showServerForm, setShowServerForm] = useState(false);
  const [editingServer, setEditingServer] = useState(null);
  const [selectedServer, setSelectedServer] = useState(null);
  const [showTargetForm, setShowTargetForm] = useState(false);
  const [editingTarget, setEditingTarget] = useState(null);
  const [showEventForm, setShowEventForm] = useState(false);
  const [editingEvent, setEditingEvent] = useState(null);
  const [showRouterForm, setShowRouterForm] = useState(false);
  const [editingRouter, setEditingRouter] = useState(null);
  const [activeTab, setActiveTab] = useState('challenges');

  const [formData, setFormData] = useState({
    name: '',
    description: '',
    category: 'web',
    difficulty: 'easy',
    points: 100,
    dollar_value: 0,
    flag: '',
    hints: ['']
  });

  useEffect(() => {
    const updateActiveTab = () => {
      const urlParams = new URLSearchParams(window.location.search);
      const tab = urlParams.get('tab');
      if (tab) {
        setActiveTab(tab);
      }
    };
    
    updateActiveTab();
    window.addEventListener('popstate', updateActiveTab);
    
    const originalPushState = window.history.pushState;
    window.history.pushState = function(...args) {
      originalPushState.apply(window.history, args);
      updateActiveTab();
    };
    
    return () => {
      window.removeEventListener('popstate', updateActiveTab);
      window.history.pushState = originalPushState;
    };
  }, []);

  const navigateToTab = (tab) => {
    setActiveTab(tab);
    const url = new URL(window.location);
    url.searchParams.set('tab', tab);
    window.history.pushState({}, '', url);
  };

  const getBreadcrumbs = () => {
    const tabInfo = {
      organizations: { category: 'People', name: 'Organizations', icon: Building },
      teams: { category: 'People', name: 'Teams', icon: UsersIcon },
      users: { category: 'People', name: 'Users', icon: UserCog },
      targets: { category: 'Range', name: 'Targets', icon: HardDrive },
      proxmox: { category: 'Range', name: 'Proxmox Servers', icon: Server },
      routers: { category: 'Range', name: 'Routers', icon: Network },
      challenges: { category: 'Game', name: 'Anchors', icon: TargetIcon },
      events: { category: 'Game', name: 'Events', icon: Calendar },
      leagues: { category: 'Game', name: 'Leagues & Seasons', icon: Trophy },
      resources: { category: 'Game', name: 'Resources', icon: Factory },
      'puzzle-chains': { category: 'Game', name: 'Puzzle Chains', icon: Network },
      courses: { category: 'Learning', name: 'Courses', icon: BookOpen },
      modules: { category: 'Learning', name: 'Modules', icon: BookOpen },
      practice: { category: 'Learning', name: 'Practice Boxes', icon: Dumbbell },
      engine: { category: 'System', name: 'Resource Engine', icon: Zap },
    };
    return tabInfo[activeTab] || tabInfo.challenges;
  };

  const queryClient = useQueryClient();
  const { toast } = useToast();

  const { data: challenges = [] } = useQuery({
    queryKey: ['challenges'],
    queryFn: () => base44.entities.Challenge.list(),
  });

  const { data: teams = [] } = useQuery({
    queryKey: ['teams'],
    queryFn: () => base44.entities.Team.list(),
  });

  const { data: users = [] } = useQuery({
    queryKey: ['users'],
    queryFn: () => base44.entities.User.list(),
  });

  const { data: proxmoxServers = [] } = useQuery({
    queryKey: ['proxmox-servers'],
    queryFn: () => base44.entities.ProxmoxServer.list(),
  });

  const { data: targets = [] } = useQuery({
    queryKey: ['targets'],
    queryFn: () => base44.entities.Target.list(),
  });

  const { data: leagues = [] } = useQuery({
    queryKey: ['leagues'],
    queryFn: () => base44.entities.League.list(),
  });

  const { data: seasons = [] } = useQuery({
    queryKey: ['seasons'],
    queryFn: () => base44.entities.Season.list('-start_date'),
  });

  const { data: events = [] } = useQuery({
    queryKey: ['events'],
    queryFn: () => base44.entities.Event.list('-start_date'),
  });

  const { data: routers = [] } = useQuery({
    queryKey: ['routers'],
    queryFn: () => base44.entities.Router.list(),
  });

  const { data: networkConnections = [] } = useQuery({
    queryKey: ['network-connections'],
    queryFn: () => base44.entities.NetworkConnection.list(),
  });

  const { data: courses = [] } = useQuery({
    queryKey: ['courses'],
    queryFn: () => base44.entities.Course.list(),
  });

  const { data: learningModules = [] } = useQuery({
    queryKey: ['learning-modules'],
    queryFn: () => base44.entities.LearningModule.list(),
  });

  const { data: puzzleChains = [] } = useQuery({
    queryKey: ['puzzle-chains'],
    queryFn: () => base44.entities.PuzzleChain.list(),
  });

  const { data: resourceTypes = [] } = useQuery({
    queryKey: ['resource-types'],
    queryFn: () => base44.entities.ResourceType.list(),
  });

  const { data: resourceGenerators = [] } = useQuery({
    queryKey: ['resource-generators'],
    queryFn: () => base44.entities.ResourceGenerator.list(),
  });

  const createChallengeMutation = useMutation({
    mutationFn: (data) => base44.entities.Challenge.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['challenges']);
      resetForm();
      toast({
        title: "Challenge Created",
        description: "The new challenge has been added successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Creating Challenge",
        description: error.message || "Failed to create challenge.",
        variant: "destructive",
      });
    }
  });

  const updateChallengeMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Challenge.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['challenges']);
      resetForm();
      toast({
        title: "Challenge Updated",
        description: "The challenge has been updated successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Updating Challenge",
        description: error.message || "Failed to update challenge.",
        variant: "destructive",
      });
    }
  });

  const deleteChallengeMutation = useMutation({
    mutationFn: (id) => base44.entities.Challenge.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['challenges']);
      toast({
        title: "Challenge Deleted",
        description: "The challenge has been removed.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Challenge",
        description: error.message || "Failed to delete challenge.",
        variant: "destructive",
      });
    }
  });

  const deleteTeamMutation = useMutation({
    mutationFn: (id) => base44.entities.Team.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['teams']);
      toast({
        title: "Team Deleted",
        description: "The team has been removed.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Team",
        description: error.message || "Failed to delete team.",
        variant: "destructive",
      });
    }
  });

  const inviteUserMutation = useMutation({
    mutationFn: async (userData) => {
      const newUser = await base44.entities.User.create({
        email: userData.email,
        full_name: userData.full_name,
        display_name: userData.display_name,
        role: userData.role,
        team_id: userData.team_id || null
      });

      await base44.integrations.Core.SendEmail({
        to: userData.email,
        subject: "Welcome to the CTF Platform!",
        body: `Hi ${userData.full_name},\n\nYou've been invited to join our CTF platform!\n\nYour account has been created. Please visit the platform and log in to get started.\n\nGood luck and happy hacking!\n\nThe CTF Team`
      });

      return newUser;
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['users']);
      toast({
        title: "User Invited",
        description: "The user has been created and an invitation email sent.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Inviting User",
        description: error.message || "Failed to invite user.",
        variant: "destructive",
      });
    }
  });

  const updateUserMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.User.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['users']);
      toast({
        title: "User Updated",
        description: "User details have been updated.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Updating User",
        description: error.message || "Failed to update user.",
        variant: "destructive",
      });
    }
  });

  const deleteUserMutation = useMutation({
    mutationFn: (id) => base44.entities.User.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['users']);
      toast({
        title: "User Deleted",
        description: "The user has been removed.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting User",
        description: error.message || "Failed to delete user.",
        variant: "destructive",
      });
    }
  });

  const createProxmoxServerMutation = useMutation({
    mutationFn: async (data) => {
      return await base44.entities.ProxmoxServer.create({
        ...data,
        connection_status: 'disconnected',
        last_connected: null
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['proxmox-servers']);
      setShowServerForm(false);
      setEditingServer(null);
      toast({
        title: "Proxmox Server Added",
        description: "The new Proxmox server has been configured.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Adding Proxmox Server",
        description: error.message || "Failed to add Proxmox server.",
        variant: "destructive",
      });
    }
  });

  const updateProxmoxServerMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.ProxmoxServer.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['proxmox-servers']);
      setShowServerForm(false);
      setEditingServer(null);
      toast({
        title: "Proxmox Server Updated",
        description: "The Proxmox server details have been updated.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Updating Proxmox Server",
        description: error.message || "Failed to update Proxmox server.",
        variant: "destructive",
      });
    }
  });

  const deleteProxmoxServerMutation = useMutation({
    mutationFn: (id) => base44.entities.ProxmoxServer.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['proxmox-servers']);
      toast({
        title: "Proxmox Server Deleted",
        description: "The Proxmox server has been removed.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Proxmox Server",
        description: error.message || "Failed to delete Proxmox server.",
        variant: "destructive",
      });
    }
  });

  const importVMsMutation = useMutation({
    mutationFn: async ({ vms, serverId }) => {
      const targetPromises = vms.map(vm =>
        base44.entities.Target.create({
          name: vm.name,
          description: `Imported from Proxmox - ${vm.os}`,
          proxmox_server_id: serverId,
          vm_id: vm.vmid,
          ip_address: vm.ip,
          os_type: vm.os,
          status: vm.status,
          services: []
        })
      );
      return await Promise.all(targetPromises);
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['targets']);
      setSelectedServer(null);
      toast({
        title: "VMs Imported",
        description: "Selected VMs have been imported as targets.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Importing VMs",
        description: error.message || "Failed to import VMs.",
        variant: "destructive",
      });
    }
  });

  const createTargetMutation = useMutation({
    mutationFn: (data) => base44.entities.Target.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['targets']);
      setShowTargetForm(false);
      setEditingTarget(null);
      toast({
        title: "Target Created",
        description: "The new target has been added successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Creating Target",
        description: error.message || "Failed to create target.",
        variant: "destructive",
      });
    }
  });

  const updateTargetMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Target.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['targets']);
      setShowTargetForm(false);
      setEditingTarget(null);
      toast({
        title: "Target Updated",
        description: "The target has been updated successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Updating Target",
        description: error.message || "Failed to update target.",
        variant: "destructive",
      });
    }
  });

  const deleteTargetMutation = useMutation({
    mutationFn: (id) => base44.entities.Target.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['targets']);
      toast({
        title: "Target Deleted",
        description: "The VM target has been removed.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Target",
        description: error.message || "Failed to delete VM target.",
        variant: "destructive",
      });
    }
  });

  const createLeagueMutation = useMutation({
    mutationFn: (data) => base44.entities.League.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['leagues']);
      toast({ title: "League Created", description: "The new league has been created successfully." });
    },
    onError: (error) => {
      toast({
        title: "Error Creating League",
        description: error.message || "Failed to create league.",
        variant: "destructive",
      });
    }
  });

  const updateLeagueMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.League.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['leagues']);
      toast({ title: "League Updated", description: "League details have been updated." });
    },
    onError: (error) => {
      toast({
        title: "Error Updating League",
        description: error.message || "Failed to update league.",
        variant: "destructive",
      });
    }
  });

  const deleteLeagueMutation = useMutation({
    mutationFn: (id) => base44.entities.League.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['leagues']);
      toast({ title: "League Deleted", description: "The league has been removed." });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting League",
        description: error.message || "Failed to delete league.",
        variant: "destructive",
      });
    }
  });

  const createSeasonMutation = useMutation({
    mutationFn: (data) => base44.entities.Season.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['seasons']);
      toast({ title: "Season Created", description: "The new season has been created successfully." });
    },
    onError: (error) => {
      toast({
        title: "Error Creating Season",
        description: error.message || "Failed to create season.",
        variant: "destructive",
      });
    }
  });

  const updateSeasonMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Season.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['seasons']);
      toast({ title: "Season Updated", description: "Season details have been updated." });
    },
    onError: (error) => {
      toast({
        title: "Error Updating Season",
        description: error.message || "Failed to update season.",
        variant: "destructive",
      });
    }
  });

  const deleteSeasonMutation = useMutation({
    mutationFn: (id) => base44.entities.Season.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['seasons']);
      toast({ title: "Season Deleted", description: "The season has been removed." });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Season",
        description: error.message || "Failed to delete season.",
        variant: "destructive",
      });
    }
  });

  const createEventMutation = useMutation({
    mutationFn: (data) => base44.entities.Event.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['events']);
      setShowEventForm(false);
      setEditingEvent(null);
      toast({ title: "Event Created", description: "The new event has been created successfully." });
    },
    onError: (error) => {
      toast({
        title: "Error Creating Event",
        description: error.message || "Failed to create event.",
        variant: "destructive",
      });
    }
  });

  const updateEventMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Event.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['events']);
      setShowEventForm(false);
      setEditingEvent(null);
      toast({ title: "Event Updated", description: "Event details have been updated." });
    },
    onError: (error) => {
      toast({
        title: "Error Updating Event",
        description: error.message || "Failed to update event.",
        variant: "destructive",
      });
    }
  });

  const deleteEventMutation = useMutation({
    mutationFn: (id) => base44.entities.Event.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['events']);
      toast({ title: "Event Deleted", description: "The event has been removed." });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Event",
        description: error.message || "Failed to delete event.",
        variant: "destructive",
      });
    }
  });

  const createRouterMutation = useMutation({
    mutationFn: (data) => base44.entities.Router.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries(['routers']);
      setShowRouterForm(false);
      setEditingRouter(null);
      toast({
        title: "Router Created",
        description: "The new router has been added successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Creating Router",
        description: error.message || "Failed to create router.",
        variant: "destructive",
      });
    }
  });

  const updateRouterMutation = useMutation({
    mutationFn: ({ id, data }) => base44.entities.Router.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries(['routers']);
      setShowRouterForm(false);
      setEditingRouter(null);
      toast({
        title: "Router Updated",
        description: "The router has been updated successfully.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Updating Router",
        description: error.message || "Failed to update router.",
        variant: "destructive",
      });
    }
  });

  const deleteRouterMutation = useMutation({
    mutationFn: (id) => base44.entities.Router.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries(['routers']);
      toast({
        title: "Router Deleted",
        description: "The router has been removed.",
      });
    },
    onError: (error) => {
      toast({
        title: "Error Deleting Router",
        description: error.message || "Failed to delete router.",
        variant: "destructive",
      });
    }
  });

  const resetForm = () => {
    setFormData({
      name: '',
      description: '',
      category: 'web',
      difficulty: 'easy',
      points: 100,
      dollar_value: 0,
      flag: '',
      hints: ['']
    });
    setEditingChallenge(null);
    setShowChallengeForm(false);
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const hints = formData.hints.filter(h => h.trim() !== '');

    if (editingChallenge) {
      updateChallengeMutation.mutate({
        id: editingChallenge.id,
        data: { ...formData, hints }
      });
    } else {
      createChallengeMutation.mutate({ ...formData, hints });
    }
  };

  const handleEditChallenge = (challenge) => {
    setEditingChallenge(challenge);
    setFormData({
      name: challenge.name,
      description: challenge.description,
      category: challenge.category,
      difficulty: challenge.difficulty,
      points: challenge.points,
      dollar_value: challenge.dollar_value || 0,
      flag: challenge.flag,
      hints: challenge.hints?.length > 0 ? challenge.hints : ['']
    });
    setShowChallengeForm(true);
  };

  const handleEditServer = (server) => {
    setEditingServer(server);
    setShowServerForm(true);
  };

  const handleEditTarget = (target) => {
    setEditingTarget(target);
    setShowTargetForm(true);
  };

  const handleEditEvent = (event) => {
    setEditingEvent(event);
    setShowEventForm(true);
  };

  const handleEditRouter = (router) => {
    setEditingRouter(router);
    setShowRouterForm(true);
  };

  return (
    <div className="min-h-screen p-6 md:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-6 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm">
            <Home className="w-4 h-4 text-gray-500" />
            <ChevronRight className="w-4 h-4 text-gray-600" />
            <span className="text-purple-400 font-medium">Admin</span>
            <ChevronRight className="w-4 h-4 text-gray-600" />
            <span className="text-gray-500">{getBreadcrumbs().category}</span>
            <ChevronRight className="w-4 h-4 text-gray-600" />
            <span className="text-gray-200 flex items-center gap-2 font-medium">
              {React.createElement(getBreadcrumbs().icon, { className: "w-4 h-4" })}
              {getBreadcrumbs().name}
            </span>
          </div>

          <Select value={activeTab} onValueChange={navigateToTab}>
            <SelectTrigger className="w-64 bg-gray-900/50 border-purple-500/20">
              <SelectValue />
            </SelectTrigger>
            <SelectContent className="bg-gray-900 border-purple-500/20">
              <div className="px-2 py-1.5 text-xs font-bold text-purple-400 uppercase">People</div>
              <SelectItem value="organizations">Organizations</SelectItem>
              <SelectItem value="teams">Teams</SelectItem>
              <SelectItem value="users">Users</SelectItem>

              <div className="px-2 py-1.5 text-xs font-bold text-cyan-400 uppercase mt-2">Range</div>
              <SelectItem value="targets">Targets</SelectItem>
              <SelectItem value="proxmox">Proxmox Servers</SelectItem>
              <SelectItem value="routers">Routers</SelectItem>

              <div className="px-2 py-1.5 text-xs font-bold text-green-400 uppercase mt-2">Game</div>
              <SelectItem value="challenges">Anchors</SelectItem>
              <SelectItem value="events">Events</SelectItem>
              <SelectItem value="leagues">Leagues & Seasons</SelectItem>
              <SelectItem value="resources">Resources</SelectItem>
              <SelectItem value="puzzle-chains">Puzzle Chains</SelectItem>

              <div className="px-2 py-1.5 text-xs font-bold text-yellow-400 uppercase mt-2">Learning</div>
              <SelectItem value="courses">Courses</SelectItem>
              <SelectItem value="modules">Modules</SelectItem>
              <SelectItem value="practice">Practice Boxes</SelectItem>

              <div className="px-2 py-1.5 text-xs font-bold text-red-400 uppercase mt-2">System</div>
              <SelectItem value="engine">Resource Engine</SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div className="space-y-6">
          {activeTab === 'challenges' && (
            <div className="space-y-6">
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardHeader>
                <div className="flex justify-between items-center">
                  <CardTitle className="text-green-400">Challenges Management</CardTitle>
                  <Button
                    onClick={() => { setShowChallengeForm(!showChallengeForm); setEditingChallenge(null); }}
                    className="bg-green-600 hover:bg-green-700"
                  >
                    <Plus className="w-4 h-4 mr-2" />
                    Add Challenge
                  </Button>
                </div>
              </CardHeader>
              {showChallengeForm && (
                <CardContent className="border-t border-green-500/10">
                  <form onSubmit={handleSubmit} className="space-y-4 mt-6">
                    <div className="grid md:grid-cols-2 gap-4">
                      <div>
                        <Label htmlFor="name" className="text-gray-300">Challenge Name</Label>
                        <Input
                          id="name"
                          value={formData.name}
                          onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                          className="bg-gray-800 border-green-500/20 text-gray-200"
                          required
                        />
                      </div>
                      <div>
                        <Label htmlFor="flag" className="text-gray-300">Flag</Label>
                        <Input
                          id="flag"
                          value={formData.flag}
                          onChange={(e) => setFormData({ ...formData, flag: e.target.value })}
                          className="bg-gray-800 border-green-500/20 text-gray-200"
                          placeholder="flag{example_flag}"
                          required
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

                    <div className="grid md:grid-cols-4 gap-4">
                      <div>
                        <Label htmlFor="category" className="text-gray-300">Category</Label>
                        <Select value={formData.category} onValueChange={(v) => setFormData({ ...formData, category: v })}>
                          <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                            <SelectItem value="web" className="text-gray-200">Web</SelectItem>
                            <SelectItem value="crypto" className="text-gray-200">Crypto</SelectItem>
                            <SelectItem value="forensics" className="text-gray-200">Forensics</SelectItem>
                            <SelectItem value="pwn" className="text-gray-200">Pwn</SelectItem>
                            <SelectItem value="reverse" className="text-gray-200">Reverse</SelectItem>
                            <SelectItem value="misc" className="text-gray-200">Misc</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>

                      <div>
                        <Label htmlFor="difficulty" className="text-gray-300">Difficulty</Label>
                        <Select value={formData.difficulty} onValueChange={(v) => setFormData({ ...formData, difficulty: v })}>
                          <SelectTrigger className="bg-gray-800 border-green-500/20 text-gray-200">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent className="bg-gray-800 border-green-500/20 text-gray-200">
                            <SelectItem value="easy" className="text-gray-200">Easy</SelectItem>
                            <SelectItem value="medium" className="text-gray-200">Medium</SelectItem>
                            <SelectItem value="hard" className="text-gray-200">Hard</SelectItem>
                            <SelectItem value="insane" className="text-gray-200">Insane</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>

                      <div>
                        <Label htmlFor="points" className="text-gray-300">Points</Label>
                        <Input
                          id="points"
                          type="number"
                          value={formData.points}
                          onChange={(e) => setFormData({ ...formData, points: parseInt(e.target.value) })}
                          className="bg-gray-800 border-green-500/20 text-gray-200"
                          required
                        />
                      </div>

                      <div>
                        <Label htmlFor="dollar_value" className="text-gray-300">Dollar Value</Label>
                        <Input
                          id="dollar_value"
                          type="number"
                          value={formData.dollar_value}
                          onChange={(e) => setFormData({ ...formData, dollar_value: parseInt(e.target.value) || 0 })}
                          className="bg-gray-800 border-green-500/20 text-gray-200"
                          placeholder="0"
                        />
                      </div>
                    </div>

                    <div>
                      <Label className="text-gray-300 mb-2 block">Hints (Optional)</Label>
                      {formData.hints.map((hint, index) => (
                        <div key={index} className="flex gap-2 mb-2">
                          <Input
                            value={hint}
                            onChange={(e) => {
                              const newHints = [...formData.hints];
                              newHints[index] = e.target.value;
                              setFormData({ ...formData, hints: newHints });
                            }}
                            placeholder={`Hint ${index + 1}`}
                            className="bg-gray-800 border-green-500/20 text-gray-200"
                          />
                          {index === formData.hints.length - 1 && (
                            <Button
                              type="button"
                              variant="outline"
                              onClick={() => setFormData({ ...formData, hints: [...formData.hints, ''] })}
                              className="border-green-500/30"
                            >
                              <Plus className="w-4 h-4" />
                            </Button>
                          )}
                        </div>
                      ))}
                    </div>

                    <div className="flex gap-3">
                      <Button type="submit" className="bg-green-600 hover:bg-green-700">
                        {editingChallenge ? 'Update' : 'Create'} Challenge
                      </Button>
                      <Button type="button" variant="outline" onClick={resetForm} className="border-gray-600">
                        Cancel
                      </Button>
                    </div>
                  </form>
                </CardContent>
              )}
            </Card>

            <div className="grid gap-4">
              {challenges.map(challenge => (
                <Card key={challenge.id} className="bg-gray-900/50 border-green-500/20">
                  <CardContent className="p-6">
                    <div className="flex justify-between items-start">
                      <div className="flex-1">
                        <h3 className="text-xl font-bold text-gray-200 mb-2">{challenge.name}</h3>
                        <div className="flex gap-2 mb-3">
                          <Badge className="bg-blue-500/20 text-blue-400">{challenge.category}</Badge>
                          <Badge className="bg-yellow-500/20 text-yellow-400">{challenge.difficulty}</Badge>
                          <Badge className="bg-green-500/20 text-green-400">{challenge.points} pts</Badge>
                          {challenge.dollar_value > 0 && (
                            <Badge className="bg-cyan-500/20 text-cyan-400">${challenge.dollar_value}</Badge>
                          )}
                          <Badge className="bg-gray-500/20 text-gray-400">{challenge.solves || 0} solves</Badge>
                        </div>
                        <p className="text-gray-400 text-sm mb-2">{challenge.description}</p>
                        <p className="text-xs text-gray-600">Flag: <code className="text-green-400">{challenge.flag}</code></p>
                      </div>
                      <div className="flex gap-2">
                        <Button
                          variant="outline"
                          size="icon"
                          onClick={() => handleEditChallenge(challenge)}
                          className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                        >
                          <Edit className="w-4 h-4" />
                        </Button>
                        <Button
                          variant="outline"
                          size="icon"
                          onClick={() => deleteChallengeMutation.mutate(challenge.id)}
                          className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
              </div>
              </div>
              )}

              {activeTab === 'targets' && (
              <div className="space-y-6">
            {showTargetForm ? (
              <>
                <Button
                  variant="outline"
                  onClick={() => {
                    setShowTargetForm(false);
                    setEditingTarget(null);
                  }}
                  className="border-gray-600"
                >
                  ← Back to Targets
                </Button>
                <TargetForm
                  onSubmit={(data) => {
                    if (editingTarget) {
                      updateTargetMutation.mutate({ id: editingTarget.id, data });
                    } else {
                      createTargetMutation.mutate(data);
                    }
                  }}
                  onCancel={() => {
                    setShowTargetForm(false);
                    setEditingTarget(null);
                  }}
                  editingTarget={editingTarget}
                  isProcessing={createTargetMutation.isPending || updateTargetMutation.isPending}
                  proxmoxServers={proxmoxServers}
                  challenges={challenges}
                />
              </>
            ) : (
              <>
                <Card className="bg-gray-900/50 border-green-500/20">
                  <CardHeader>
                    <div className="flex justify-between items-center">
                      <CardTitle className="text-green-400">VM Targets</CardTitle>
                      <Button
                        onClick={() => { setShowTargetForm(true); setEditingTarget(null); }}
                        className="bg-cyan-600 hover:bg-cyan-700"
                      >
                        <Plus className="w-4 h-4 mr-2" />
                        Add Target
                      </Button>
                    </div>
                  </CardHeader>
                </Card>
                <TargetsList
                  targets={targets}
                  servers={proxmoxServers}
                  challenges={challenges}
                  onDelete={(id) => deleteTargetMutation.mutate(id)}
                  onEdit={handleEditTarget}
                />
              </>
              )}
              </div>
              )}

              {activeTab === 'proxmox' && (
              <div className="space-y-6">
            {showServerForm && !selectedServer && (
              <>
                <Button
                  variant="outline"
                  onClick={() => {
                    setShowServerForm(false);
                    setEditingServer(null);
                  }}
                  className="border-gray-600"
                >
                  ← Back to Servers
                </Button>
                <ProxmoxServerForm
                  onSubmit={(data) => {
                    if (editingServer) {
                      updateProxmoxServerMutation.mutate({ id: editingServer.id, data });
                    } else {
                      createProxmoxServerMutation.mutate(data);
                    }
                  }}
                  onCancel={() => {
                    setShowServerForm(false);
                    setEditingServer(null);
                  }}
                  editingServer={editingServer}
                  isProcessing={createProxmoxServerMutation.isPending || updateProxmoxServerMutation.isPending}
                />
              </>
            )}

            {selectedServer && (
              <div className="space-y-6">
                <Button
                  variant="outline"
                  onClick={() => setSelectedServer(null)}
                  className="border-gray-600"
                >
                  ← Back to Servers
                </Button>
                <VMSelector
                  server={selectedServer}
                  onImportVMs={(vms, serverId) => importVMsMutation.mutate({ vms, serverId })}
                  isLoading={importVMsMutation.isPending}
                />
              </div>
            )}

            {!showServerForm && !selectedServer && (
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <div className="flex justify-between items-center">
                    <CardTitle className="text-green-400">Proxmox Servers</CardTitle>
                    <Button
                      onClick={() => { setShowServerForm(true); setEditingServer(null); }}
                      className="bg-green-600 hover:bg-green-700"
                    >
                      <Plus className="w-4 h-4 mr-2" />
                      Add Server
                    </Button>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    {proxmoxServers.map((server) => (
                      <div
                        key={server.id}
                        className="flex items-center justify-between p-4 bg-gray-800/50 rounded-lg border border-green-500/10"
                      >
                        <div className="flex-1">
                          <h3 className="font-bold text-gray-200 mb-1">{server.name}</h3>
                          <p className="text-sm text-gray-400">
                            {server.ip_address}:{server.port} • {server.username}
                          </p>
                          <Badge className={`mt-1 ${server.connection_status === 'connected' ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'}`}>
                            {server.connection_status}
                          </Badge>
                        </div>
                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            onClick={() => setSelectedServer(server)}
                            className="border-cyan-500/30 text-cyan-400 hover:bg-cyan-500/10"
                          >
                            <HardDrive className="w-4 h-4 mr-2" />
                            View VMs
                          </Button>
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => handleEditServer(server)}
                            className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                          >
                            <Edit className="w-4 h-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => deleteProxmoxServerMutation.mutate(server.id)}
                            className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                    ))}
                    {proxmoxServers.length === 0 && (
                      <div className="text-center py-8">
                        <Server className="w-12 h-12 mx-auto mb-4 text-gray-600" />
                        <p className="text-gray-500">No Proxmox servers configured</p>
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>
              )}
              </div>
              )}

              {activeTab === 'routers' && (
              <div className="space-y-6">
            {showRouterForm ? (
              <>
                <Button
                  variant="outline"
                  onClick={() => {
                    setShowRouterForm(false);
                    setEditingRouter(null);
                  }}
                  className="border-gray-600"
                >
                  ← Back to Routers
                </Button>
                <RouterForm
                  onSubmit={(data) => {
                    if (editingRouter) {
                      updateRouterMutation.mutate({ id: editingRouter.id, data });
                    } else {
                      createRouterMutation.mutate(data);
                    }
                  }}
                  onCancel={() => {
                    setShowRouterForm(false);
                    setEditingRouter(null);
                  }}
                  editingRouter={editingRouter}
                  isProcessing={createRouterMutation.isPending || updateRouterMutation.isPending}
                />
              </>
            ) : (
              <Card className="bg-gray-900/50 border-green-500/20">
                <CardHeader>
                  <div className="flex justify-between items-center">
                    <CardTitle className="text-green-400">Network Routers</CardTitle>
                    <Button
                      onClick={() => { setShowRouterForm(true); setEditingRouter(null); }}
                      className="bg-cyan-600 hover:bg-cyan-700"
                    >
                      <Plus className="w-4 h-4 mr-2" />
                      Add Router
                    </Button>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    {routers.map((router) => (
                      <div
                        key={router.id}
                        className="flex items-center justify-between p-4 bg-gray-800/50 rounded-lg border border-green-500/10"
                      >
                        <div className="flex-1">
                          <div className="flex items-center gap-3 mb-2">
                            <h3 className="font-bold text-gray-200">{router.name}</h3>
                            <Badge className={
                              router.status === 'online' ? 'bg-green-500/20 text-green-400' :
                                router.status === 'offline' ? 'bg-red-500/20 text-red-400' :
                                  router.status === 'degraded' ? 'bg-yellow-500/20 text-yellow-400' :
                                    'bg-gray-500/20 text-gray-400'
                            }>
                              {router.status}
                            </Badge>
                          </div>
                          <div className="flex flex-wrap gap-3 text-sm text-gray-400">
                            <span>🌐 {router.ip_address}</span>
                            {router.vendor && <span>🏢 {router.vendor}</span>}
                            {router.model && <span>📦 {router.model}</span>}
                            {router.interfaces?.length > 0 && (
                              <Badge variant="outline" className="text-xs border-green-500/30 text-green-400">
                                {router.interfaces.length} interfaces
                              </Badge>
                            )}
                          </div>
                        </div>
                        <div className="flex gap-2">
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => handleEditRouter(router)}
                            className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                          >
                            <Edit className="w-4 h-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="icon"
                            onClick={() => deleteRouterMutation.mutate(router.id)}
                            className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                    ))}
                    {routers.length === 0 && (
                      <div className="text-center py-8">
                        <Network className="w-12 h-12 mx-auto mb-4 text-gray-600" />
                        <p className="text-gray-500">No routers configured</p>
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>
              )}
              </div>
              )}

              {activeTab === 'organizations' && <OrganizationManager />}

              {activeTab === 'leagues' && (
              <div>
            <LeagueSeasonManager
              leagues={leagues}
              seasons={seasons}
              onCreateLeague={(data) => createLeagueMutation.mutate(data)}
              onUpdateLeague={(id, data) => updateLeagueMutation.mutate({ id, data })}
              onDeleteLeague={(id) => deleteLeagueMutation.mutate(id)}
              onCreateSeason={(data) => createSeasonMutation.mutate(data)}
              onUpdateSeason={(id, data) => updateSeasonMutation.mutate({ id, data })}
              onDeleteSeason={(id) => deleteSeasonMutation.mutate(id)}
              isProcessing={
                createLeagueMutation.isPending ||
                updateLeagueMutation.isPending ||
                createSeasonMutation.isPending ||
                updateSeasonMutation.isPending ||
                deleteLeagueMutation.isPending ||
                deleteSeasonMutation.isPending
                }
                />
                </div>
                )}

                {activeTab === 'events' && (
                <div className="space-y-6">
            {!showEventForm ? (
              <>
                <Card className="bg-gray-900/50 border-green-500/20">
                  <CardHeader>
                    <div className="flex justify-between items-center">
                      <CardTitle className="text-green-400">Event Management</CardTitle>
                      <Button
                        onClick={() => { setShowEventForm(true); setEditingEvent(null); }}
                        className="bg-green-600 hover:bg-green-700"
                      >
                        <Plus className="w-4 h-4 mr-2" />
                        Create Event
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent>
                    {events.length === 0 ? (
                      <div className="text-center py-8">
                        <Calendar className="w-12 h-12 mx-auto mb-4 text-gray-600" />
                        <p className="text-gray-500">No events created yet</p>
                      </div>
                    ) : (
                      <div className="space-y-4">
                        {events.map((event, index) => (
                          <motion.div
                            key={event.id}
                            initial={{ opacity: 0, x: -20 }}
                            animate={{ opacity: 1, x: 0 }}
                            transition={{ delay: index * 0.05 }}
                            className="p-4 bg-gray-800/50 rounded-lg border border-green-500/10"
                          >
                            <div className="flex justify-between items-start">
                              <div className="flex-1">
                                <div className="flex items-center gap-3 mb-2">
                                  <h3 className="font-bold text-gray-200 text-lg">{event.name}</h3>
                                  {event.is_active && (
                                    <Badge className="bg-green-500/20 text-green-400">Live</Badge>
                                  )}
                                  <Badge className="bg-blue-500/20 text-blue-400">
                                    {event.competition_type}
                                  </Badge>
                                </div>
                                <div className="flex flex-wrap gap-3 text-sm text-gray-400 mb-2">
                                  <span>📅 {new Date(event.start_date).toLocaleDateString()}</span>
                                  <span>📍 {event.location_type}</span>
                                  <span>🏆 {event.participating_leagues?.length || 0} leagues</span>
                                  <span>🎯 {event.challenges?.length || 0} challenges</span>
                                </div>
                                {event.description && (
                                  <p className="text-sm text-gray-500">{event.description}</p>
                                )}
                              </div>
                              <div className="flex gap-2">
                                <Button
                                  variant="outline"
                                  size="icon"
                                  onClick={() => handleEditEvent(event)}
                                  className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                                >
                                  <Edit className="w-4 h-4" />
                                </Button>
                                <Button
                                  variant="outline"
                                  size="icon"
                                  onClick={() => deleteEventMutation.mutate(event.id)}
                                  className="border-red-500/30 text-red-400 hover:bg-red-500/10"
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
              </>
            ) : (
              <>
                <Button
                  variant="outline"
                  onClick={() => {
                    setShowEventForm(false);
                    setEditingEvent(null);
                  }}
                  className="border-gray-600"
                >
                  ← Back to Events
                </Button>
                <EventForm
                  onSubmit={(data) => {
                    if (editingEvent) {
                      updateEventMutation.mutate({ id: editingEvent.id, data });
                    } else {
                      createEventMutation.mutate(data);
                    }
                  }}
                  onCancel={() => {
                    setShowEventForm(false);
                    setEditingEvent(null);
                  }}
                  editingEvent={editingEvent}
                  isProcessing={createEventMutation.isPending || updateEventMutation.isPending}
                  seasons={seasons}
                  leagues={leagues}
                  challenges={challenges}
                />
              </>
              )}
              </div>
              )}

              {activeTab === 'users' && (
              <UserManagementTab
              users={users}
              teams={teams}
              onInviteUser={(userData) => inviteUserMutation.mutate(userData)}
              onUpdateUser={(id, data) => updateUserMutation.mutate({ id, data })}
              onDeleteUser={(id) => deleteUserMutation.mutate(id)}
              isProcessing={inviteUserMutation.isPending || updateUserMutation.isPending || deleteUserMutation.isPending}
              />
              )}

              {activeTab === 'teams' && (
              <div>
            <Card className="bg-gray-900/50 border-green-500/20">
              <CardHeader>
                <CardTitle className="text-green-400">Teams Overview</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {teams.map(team => (
                    <div key={team.id} className="flex justify-between items-center p-4 bg-gray-800/50 rounded-lg border border-green-500/10">
                      <div>
                        <h3 className="font-bold text-gray-200">{team.name}</h3>
                        <p className="text-sm text-gray-500">
                          {team.total_points} points • {team.challenges_solved?.length || 0} challenges solved
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="icon"
                        onClick={() => deleteTeamMutation.mutate(team.id)}
                        className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  ))}
                </div>
              </CardContent>
              </Card>
              </div>
              )}

              {activeTab === 'courses' && (
              <div>
            <CourseManager
              courses={courses}
              learningModules={learningModules}
              targets={targets}
              challenges={challenges}
              />
              </div>
              )}

              {activeTab === 'modules' && (
              <div>
            <LearningModuleManager
              modules={learningModules}
              targets={targets}
              challenges={challenges}
              courses={courses}
              />
              </div>
              )}

              {activeTab === 'practice' && (
              <div>
            <LearningModuleManager
              modules={learningModules}
              targets={targets}
              challenges={challenges}
              courses={courses}
              isPracticeMode={true}
              />
              </div>
              )}

              {activeTab === 'puzzle-chains' && (
              <div>
            <PuzzleChainManager
              chains={puzzleChains}
              challenges={challenges}
              targets={targets}
              />
              </div>
              )}

              {activeTab === 'resources' && (
              <div>
            <ResourceManager
              resourceTypes={resourceTypes}
              generators={resourceGenerators}
              targets={targets}
              />
              </div>
              )}

              {activeTab === 'engine' && <ResourceEngine />}
              </div>
      </div>
    </div>
  );
}
