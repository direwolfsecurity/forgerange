// src/pages/admin/components/UserModal.jsx
import { useEffect, useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectTrigger, SelectContent, SelectItem, SelectValue } from "@/components/ui/select";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/api/forgerange/base";
import { useToast } from "@/components/ui/use-toast";

export default function UserModal({ open, onClose, onSuccess, editUser }) {
  const { user: currentUser } = useAuth();
  const { add } = useToast();

  const isEdit = !!editUser;

  const [loading, setLoading] = useState(false);
  const [orgs, setOrgs] = useState([]);
  const [teams, setTeams] = useState([]);
  const [form, setForm] = useState({
    username: "",
    email: "",
    password: "",
    role: "player",
    org_id: "",
    team_id: "",
  });

  // -------------------------------------------------------
  // Load Orgs + Teams on modal open
  // -------------------------------------------------------
  useEffect(() => {
    if (!open) return;

    async function loadData() {
      try {
        // Admin loads all orgs, instructor loads only their org
        const orgRes = await api.get("/organizations");
        let orgList = orgRes.data;

        if (currentUser.role === "instructor") {
          orgList = orgList.filter((o) => o.id === currentUser.org_id);
        }

        setOrgs(orgList);

        // If editing → load teams for user org
        if (isEdit) {
          const teamRes = await api.get("/teams");
          const teamsFiltered = teamRes.data.filter(
            (t) => t.org_id === editUser.org_id
          );
          setTeams(teamsFiltered);
        }
      } catch (err) {
        console.error("Error loading org or team data:", err);
      }
    }

    loadData();

    // preload form if editing
    if (isEdit) {
      setForm({
        username: editUser.username,
        email: editUser.email,
        password: "",
        role: editUser.role,
        org_id: editUser.org_id || "",
        team_id: editUser.team_id || "",
      });
    } else {
      setForm({
        username: "",
        email: "",
        password: "",
        role: "player",
        org_id: currentUser.role === "instructor" ? currentUser.org_id : "",
        team_id: "",
      });
    }
  }, [open]);

  // -------------------------------------------------------
  // When org changes → fetch teams for that org
  // -------------------------------------------------------
  async function loadTeamsForOrg(orgId) {
    if (!orgId) {
      setTeams([]);
      return;
    }
    const teamRes = await api.get("/teams");
    setTeams(teamRes.data.filter((t) => t.org_id === orgId));
  }

  // -------------------------------------------------------
  // Handle Input Change
  // -------------------------------------------------------
  const updateForm = (field, value) => {
    setForm((prev) => ({ ...prev, [field]: value }));

    if (field === "org_id") loadTeamsForOrg(value);
  };

  // -------------------------------------------------------
  // Submit
  // -------------------------------------------------------
  async function handleSubmit() {
    setLoading(true);
    try {
      if (isEdit) {
        await api.put(`/users/${editUser.id}`, form);
        add({ title: "User Updated", description: "User details saved." });
      } else {
        await api.post("/users", form);
        add({ title: "User Created", description: "User added successfully." });
      }

      onSuccess();
      onClose();
    } catch (err) {
      console.error("Error saving user:", err);
      add({ title: "Error", description: err.response?.data?.detail || "Failed to save user.", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="bg-gray-900 text-gray-200 border border-purple-500/30 shadow-xl shadow-purple-500/20">
        <DialogHeader>
          <DialogTitle className="text-purple-300 tracking-wide">
            {isEdit ? "Edit User" : "Create User"}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4 mt-4">

          {/* Username */}
          <div>
            <label className="text-sm text-gray-400">Username</label>
            <Input
              value={form.username}
              onChange={(e) => updateForm("username", e.target.value)}
              className="bg-gray-800 border-purple-500/40 text-gray-100"
            />
          </div>

          {/* Email */}
          <div>
            <label className="text-sm text-gray-400">Email</label>
            <Input
              value={form.email}
              onChange={(e) => updateForm("email", e.target.value)}
              className="bg-gray-800 border-purple-500/40 text-gray-100"
            />
          </div>

          {/* Password */}
          <div>
            <label className="text-sm text-gray-400">
              {isEdit ? "New Password (optional)" : "Password"}
            </label>
            <Input
              type="password"
              value={form.password}
              onChange={(e) => updateForm("password", e.target.value)}
              className="bg-gray-800 border-purple-500/40 text-gray-100"
            />
          </div>

          {/* Role */}
          <div>
            <label className="text-sm text-gray-400">Role</label>
            <Select
              value={form.role}
              onValueChange={(val) => updateForm("role", val)}
            >
              <SelectTrigger className="bg-gray-800 border-purple-500/40 text-gray-100">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="admin">Admin</SelectItem>
                <SelectItem value="instructor">Instructor</SelectItem>
                <SelectItem value="player">Player</SelectItem>
                <SelectItem value="observer">Observer</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {/* Organization */}
          <div>
            <label className="text-sm text-gray-400">Organization</label>
            <Select
              value={form.org_id}
              onValueChange={(val) => updateForm("org_id", val)}
              disabled={currentUser.role === "instructor"}
            >
              <SelectTrigger className="bg-gray-800 border-purple-500/40 text-gray-100">
                <SelectValue placeholder="Select organization" />
              </SelectTrigger>
              <SelectContent>
                {orgs.map((org) => (
                  <SelectItem key={org.id} value={org.id}>
                    {org.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Team */}
          <div>
            <label className="text-sm text-gray-400">Team</label>
            <Select
              value={form.team_id}
              onValueChange={(val) => updateForm("team_id", val)}
            >
              <SelectTrigger className="bg-gray-800 border-purple-500/40 text-gray-100">
                <SelectValue placeholder="Select team" />
              </SelectTrigger>
              <SelectContent>
                {teams.map((team) => (
                  <SelectItem key={team.id} value={team.id}>
                    {team.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Submit Button */}
          <Button
            onClick={handleSubmit}
            disabled={loading}
            className="w-full bg-purple-600 hover:bg-purple-500 text-black font-semibold"
          >
            {loading ? "Saving..." : isEdit ? "Save Changes" : "Create User"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
