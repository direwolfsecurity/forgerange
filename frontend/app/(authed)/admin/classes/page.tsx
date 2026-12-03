"use client";

// Classes: the layer between the school and its teams and players.
// Instructors see every class in their school; only a class's own
// instructors (or a super admin) can change it. The backend says which
// (can_manage), never the page.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { WHEN_LABEL, classDates, type SchoolClass } from "@/lib/api/classes";
import type { Organization } from "@/lib/types";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadTeams, canWriteTeams } from "@/lib/capabilities/teams";
import { Button } from "@/components/ui/button";
import { Plus } from "lucide-react";

import { ClassFormDialog } from "./_components/ClassFormDialog";

export default function ClassesPage() {
  const { capabilities } = useAppShell();
  const router = useRouter();
  const canRead = canReadTeams(capabilities);
  const canCreate = canWriteTeams(capabilities);
  const isPlatformAdmin = capabilities.includes("*") || capabilities.includes("platform:admin");

  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false);
      return;
    }
    setError(null);
    try {
      setClasses((await api.listClasses()) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load classes");
    } finally {
      setLoading(false);
    }
  }, [canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!isPlatformAdmin) return;
    api
      .listOrgs()
      .then((o) => setOrgs(o ?? []))
      .catch(() => setOrgs([]));
  }, [isPlatformAdmin]);

  if (!canRead) {
    return <div className="p-6 text-sm text-muted-foreground">Classes are for instructors and admins.</div>;
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Classes</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            A class holds students, its instructors and its teams. A student can be in more than one
            class; a team is in one. Only a class&apos;s own instructors or a super admin can change it.
          </p>
        </div>
        {canCreate && (
          <Button onClick={() => setFormOpen(true)}>
            <Plus className="w-4 h-4 mr-1" />
            New class
          </Button>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
      )}
      {loading && <p className="text-sm text-muted-foreground">Loading…</p>}

      {!loading && classes.length === 0 && (
        <p className="text-sm text-muted-foreground">No classes yet. Make one with New class.</p>
      )}

      {classes.length > 0 && (
        <div className="rounded-md border overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-muted/40 text-left">
              <tr>
                <th className="px-3 py-2">Class</th>
                <th className="px-3 py-2">Dates</th>
                <th className="px-3 py-2">Instructors</th>
                <th className="px-3 py-2 text-right">Students</th>
                <th className="px-3 py-2 text-right">Teams</th>
              </tr>
            </thead>
            <tbody>
              {classes.map((c) => (
                <tr key={c.id} className={`border-t ${c.when === "past" ? "opacity-60" : ""}`}>
                  <td className="px-3 py-2 font-medium">
                    <Link href={`/admin/classes/${c.id}`} className="hover:underline">
                      {c.name}
                    </Link>
                    {c.can_manage && <span className="ml-2 text-xs text-muted-foreground">yours</span>}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {classDates(c)}
                    <span className="ml-2 text-xs text-muted-foreground">{WHEN_LABEL[c.when]}</span>
                  </td>
                  <td className="px-3 py-2">{c.instructors.join(", ") || "—"}</td>
                  <td className="px-3 py-2 text-right">{c.student_count}</td>
                  <td className="px-3 py-2 text-right">{c.team_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ClassFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        editing={null}
        orgs={orgs}
        onSaved={(id) => router.push(`/admin/classes/${id}`)}
      />
    </div>
  );
}
