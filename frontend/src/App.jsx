// src/App.jsx
import { Routes, Route, Navigate } from "react-router-dom";

import Layout from "@/pages/Layout.jsx";
import Dashboard from "@/pages/Dashboard.jsx";
import Learn from "@/pages/Learn.jsx";
import NotFound from "@/pages/NotFound.jsx";
import LoginPage from "@/pages/Login.jsx";

import AdminUsers from "@/pages/admin/Users.jsx";
import AdminOrganizations from "@/pages/admin/Organizations.jsx";
import AdminTeams from "@/pages/admin/Teams.jsx";

import AdminTargets from "@/pages/admin/Targets.jsx";
import AdminProxmox from "@/pages/admin/Proxmox.jsx";
import AdminRouters from "@/pages/admin/Routers.jsx";

import AdminAnchors from "@/pages/admin/Anchors.jsx";
import AdminEvents from "@/pages/admin/Events.jsx";
import AdminLeagues from "@/pages/admin/Leagues.jsx";
import AdminSeasons from "@/pages/admin/Seasons.jsx";
import AdminResources from "@/pages/admin/Resources.jsx";
import AdminPuzzleChains from "@/pages/admin/PuzzleChains.jsx";

import AdminCourses from "@/pages/admin/Courses.jsx";
import AdminModules from "@/pages/admin/Modules.jsx";
import AdminPracticeBoxes from "@/pages/admin/PracticeBoxes.jsx";

import AdminSettings from "@/pages/admin/Settings.jsx";

import { Toaster } from "@/components/ui/toaster";
import { useAuth } from "@/context/AuthContext";

// =============================
// AUTH GUARDS
// =============================
function RequireAuth({ children }) {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return <div className="p-6 text-gray-400">Checking session…</div>;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return children;
}

function RequireAdmin({ children }) {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return <div className="p-6 text-gray-400">Checking session…</div>;
  }

  if (!user || user.role !== "admin") {
    return <Navigate to="/dashboard" replace />;
  }

  return children;
}

// =============================
// MAIN ROUTER
// =============================
export default function App() {
  return (
    <>
      <Routes>
        {/* Public */}
        <Route path="/login" element={<LoginPage />} />

        {/* Protected (wrapped in Layout) */}
        <Route element={<Layout />}>
          <Route
            path="/dashboard"
            element={
              <RequireAuth>
                <Dashboard />
              </RequireAuth>
            }
          />

          <Route
            path="/learn"
            element={
              <RequireAuth>
                <Learn />
              </RequireAuth>
            }
          />

          {/* --------- ADMIN: PEOPLE --------- */}
          <Route
            path="/admin/organizations"
            element={
              <RequireAdmin>
                <AdminOrganizations />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/teams"
            element={
              <RequireAdmin>
                <AdminTeams />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/users"
            element={
              <RequireAdmin>
                <AdminUsers />
              </RequireAdmin>
            }
          />

          {/* --------- ADMIN: RANGE --------- */}
          <Route
            path="/admin/targets"
            element={
              <RequireAdmin>
                <AdminTargets />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/proxmox"
            element={
              <RequireAdmin>
                <AdminProxmox />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/routers"
            element={
              <RequireAdmin>
                <AdminRouters />
              </RequireAdmin>
            }
          />

          {/* --------- ADMIN: GAME --------- */}
          <Route
            path="/admin/anchors"
            element={
              <RequireAdmin>
                <AdminAnchors />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/events"
            element={
              <RequireAdmin>
                <AdminEvents />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/leagues"
            element={
              <RequireAdmin>
                <AdminLeagues />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/seasons"
            element={
              <RequireAdmin>
                <AdminSeasons />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/resources"
            element={
              <RequireAdmin>
                <AdminResources />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/puzzle-chains"
            element={
              <RequireAdmin>
                <AdminPuzzleChains />
              </RequireAdmin>
            }
          />

          {/* --------- ADMIN: LEARNING --------- */}
          <Route
            path="/admin/courses"
            element={
              <RequireAdmin>
                <AdminCourses />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/modules"
            element={
              <RequireAdmin>
                <AdminModules />
              </RequireAdmin>
            }
          />
          <Route
            path="/admin/practice-boxes"
            element={
              <RequireAdmin>
                <AdminPracticeBoxes />
              </RequireAdmin>
            }
          />

          {/* --------- ADMIN: SYSTEM --------- */}
          <Route
            path="/admin/settings"
            element={
              <RequireAdmin>
                <AdminSettings />
              </RequireAdmin>
            }
          />

          {/* Redirect root */}
          <Route path="/" element={<Navigate to="/dashboard" replace />} />

          {/* Catch-all */}
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>

      <Toaster />
    </>
  );
}
