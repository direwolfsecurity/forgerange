// frontend/app/(authed)/admin/experiences/page.tsx
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { useAppShell } from "@/components/shell/AppShellContext";

import { Button } from "@/components/ui/button";

import { experiencesApi } from "@/lib/api/experiences";
import type { ExperienceOut } from "@/lib/api/experiences";


/* ======================================================
 * Page
 * ====================================================== */

export default function ExperiencesPage() {
  const { capabilities } = useAppShell();

  const canRead = capabilities.includes("content:read");

const [experiences, setExperiences] = useState<ExperienceOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    if (!canRead) return;

    setLoading(true);
    setError(null);

    try {
      const data = await experiencesApi.list();
      setExperiences(data ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load experiences"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [canRead]);

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view experiences.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading experiences…
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold">Experiences</h1>
        <p className="text-sm text-muted-foreground">
          Author and manage learning experiences in your organization.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {/* Table */}
      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Name</th>
              <th className="px-3 py-2 text-left">Mode</th>
              <th className="px-3 py-2 text-left">Lifecycle</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {experiences.map((exp) => (
              <tr key={exp.id} className="border-t hover:bg-muted/30">
                <td className="px-3 py-2 font-medium">
                  {exp.name}
                </td>

                <td className="px-3 py-2 text-muted-foreground">
                  {exp.mode ?? "—"}
                </td>

                <td className="px-3 py-2">
                  <span className="rounded-md bg-muted px-2 py-1 text-xs">
                    {exp.lifecycle_state ?? "draft"}
                  </span>
                </td>

                <td className="px-3 py-2 text-right">
                  <Button asChild variant="outline" size="sm">
                    <Link href={`/admin/experiences/${exp.id}/authoring`}>
                      Author
                    </Link>
                  </Button>
                </td>
              </tr>
            ))}

            {experiences.length === 0 && (
              <tr>
                <td
                  colSpan={4}
                  className="px-3 py-4 text-center text-muted-foreground"
                >
                  No experiences found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
