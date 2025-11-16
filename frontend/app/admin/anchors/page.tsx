"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { Anchor, AnchorCreate, AnchorUpdate } from "@/types/anchor";
import type { Target } from "@/types/target";

const ANCHORS_API = "/api/admin/anchors";
const TARGETS_API = "/api/admin/targets";

async function fetchAnchors(): Promise<Anchor[]> {
  const res = await fetch(ANCHORS_API, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch anchors");
  return res.json();
}

async function fetchTargets(): Promise<Target[]> {
  const res = await fetch(TARGETS_API, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to fetch targets");
  return res.json();
}

async function createAnchor(data: AnchorCreate): Promise<Anchor> {
  const res = await fetch(ANCHORS_API, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Failed to create anchor");
  return res.json();
}

async function updateAnchor(id: string, data: AnchorUpdate): Promise<Anchor> {
  const res = await fetch(`${ANCHORS_API}/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Failed to update anchor");
  return res.json();
}

async function deleteAnchor(id: string): Promise<void> {
  const res = await fetch(`${ANCHORS_API}/${id}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to delete anchor");
}

export default function AnchorsPage() {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Anchor | null>(null);

  const [form, setForm] = useState<AnchorCreate>({
    target_id: undefined,
    name: "",
    description: "",
    points: 100,
    cvss_weight: undefined,
    mitre_technique_id: "",
    mitre_tactic_id: "",
  });

  const {
    data: anchors,
    isLoading: anchorsLoading,
    isError: anchorsError,
    error: anchorsErrorObj,
  } = useQuery({
    queryKey: ["anchors"],
    queryFn: fetchAnchors,
  });

  const {
    data: targets,
    isLoading: targetsLoading,
    isError: targetsError,
    error: targetsErrorObj,
  } = useQuery({
    queryKey: ["targets"],
    queryFn: fetchTargets,
  });

  const createMutation = useMutation({
    mutationFn: createAnchor,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["anchors"] });
      resetForm();
    },
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { id: string; data: AnchorUpdate }) =>
      updateAnchor(vars.id, vars.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["anchors"] });
      setEditing(null);
      resetForm();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteAnchor(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["anchors"] });
    },
  });

  const resetForm = () => {
    setForm({
      target_id: undefined,
      name: "",
      description: "",
      points: 100,
      cvss_weight: undefined,
      mitre_technique_id: "",
      mitre_tactic_id: "",
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name?.trim()) return;

    if (editing) {
      const updateData: AnchorUpdate = {
        target_id: form.target_id || undefined,
        name: form.name,
        description: form.description,
        points: form.points,
        cvss_weight: form.cvss_weight,
        mitre_technique_id: form.mitre_technique_id || undefined,
        mitre_tactic_id: form.mitre_tactic_id || undefined,
      };
      updateMutation.mutate({ id: editing.id, data: updateData });
    } else {
      createMutation.mutate({
        target_id: form.target_id || undefined,
        name: form.name,
        description: form.description,
        points: form.points,
        cvss_weight: form.cvss_weight,
        mitre_technique_id: form.mitre_technique_id || undefined,
        mitre_tactic_id: form.mitre_tactic_id || undefined,
      });
    }
  };

  const startEdit = (anchor: Anchor) => {
    setEditing(anchor);
    setForm({
      target_id: anchor.target_id || undefined,
      name: anchor.name,
      description: anchor.description ?? "",
      points: anchor.points ?? 100,
      cvss_weight: anchor.cvss_weight ?? undefined,
      mitre_technique_id: anchor.mitre_technique_id ?? "",
      mitre_tactic_id: anchor.mitre_tactic_id ?? "",
    });
  };

  const cancelEdit = () => {
    setEditing(null);
    resetForm();
  };

  const findTargetLabel = (id: string | null | undefined) => {
    if (!id || !targets) return "";
    const t = targets.find((t) => t.id === id);
    if (!t) return id;
    return `${t.hostname} (${t.ip})`;
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold mb-1">Anchors</h1>
        <p className="text-sm text-muted-foreground">
          Core scoring anchors tied to targets, MITRE techniques, and Dreyfus
          levels (coming later).
        </p>
      </div>

      {/* Form card */}
      <div className="rounded-xl border bg-card p-4 shadow-sm">
        <h2 className="text-lg font-medium mb-3">
          {editing ? "Edit Anchor" : "Create Anchor"}
        </h2>

        <form onSubmit={handleSubmit} className="grid gap-3 md:grid-cols-2">
          {/* Target */}
          <div className="md:col-span-1">
            <label className="block text-sm font-medium mb-1">
              Target (optional)
            </label>
            {targetsLoading ? (
              <p className="text-xs text-muted-foreground">Loading targets…</p>
            ) : targetsError ? (
              <p className="text-xs text-red-500">
                Error loading targets: {(targetsErrorObj as Error).message}
              </p>
            ) : (
              <select
                className="w-full rounded-md border px-3 py-2 text-sm bg-background"
                value={form.target_id ?? ""}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    target_id: e.target.value || undefined,
                  }))
                }
              >
                <option value="">— Unlinked —</option>
                {targets?.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.hostname} ({t.ip})
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* Name */}
          <div className="md:col-span-1">
            <label className="block text-sm font-medium mb-1">Name</label>
            <input
              className="w-full rounded-md border px-3 py-2 text-sm bg-background"
              value={form.name}
              onChange={(e) =>
                setForm((f) => ({ ...f, name: e.target.value }))
              }
              required
            />
          </div>

          {/* Points */}
          <div className="md:col-span-1">
            <label className="block text-sm font-medium mb-1">Points</label>
            <input
              type="number"
              className="w-full rounded-md border px-3 py-2 text-sm bg-background"
              value={form.points ?? 0}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  points: Number(e.target.value) || 0,
                }))
              }
              min={0}
            />
          </div>

          {/* CVSS weight */}
          <div className="md:col-span-1">
            <label className="block text-sm font-medium mb-1">
              CVSS Weight (optional)
            </label>
            <input
              type="number"
              step="0.1"
              className="w-full rounded-md border px-3 py-2 text-sm bg-background"
              value={form.cvss_weight ?? ""}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  cvss_weight:
                    e.target.value === "" ? undefined : Number(e.target.value),
                }))
              }
              min={0}
              max={10}
            />
          </div>

          {/* MITRE Technique */}
          <div className="md:col-span-1">
            <label className="block text-sm font-medium mb-1">
              MITRE Technique ID (optional)
            </label>
            <input
              className="w-full rounded-md border px-3 py-2 text-sm bg-background"
              placeholder="e.g. T1046"
              value={form.mitre_technique_id ?? ""}
              onChange={(e) =>
                setForm((f) => ({ ...f, mitre_technique_id: e.target.value }))
              }
            />
          </div>

          {/* MITRE Tactic */}
          <div className="md:col-span-1">
            <label className="block text-sm font-medium mb-1">
              MITRE Tactic ID (optional)
            </label>
            <input
              className="w-full rounded-md border px-3 py-2 text-sm bg-background"
              placeholder="e.g. TA0001"
              value={form.mitre_tactic_id ?? ""}
              onChange={(e) =>
                setForm((f) => ({ ...f, mitre_tactic_id: e.target.value }))
              }
            />
          </div>

          {/* Description */}
          <div className="md:col-span-2">
            <label className="block text-sm font-medium mb-1">
              Description
            </label>
            <textarea
              className="w-full rounded-md border px-3 py-2 text-sm bg-background"
              rows={3}
              value={form.description ?? ""}
              onChange={(e) =>
                setForm((f) => ({ ...f, description: e.target.value }))
              }
            />
          </div>

          {/* Buttons */}
          <div className="flex gap-2 mt-2 md:col-span-2">
            <button
              type="submit"
              className="inline-flex items-center rounded-md border px-3 py-1.5 text-sm font-medium bg-primary text-primary-foreground"
              disabled={createMutation.isPending || updateMutation.isPending}
            >
              {editing ? "Save Changes" : "Create Anchor"}
            </button>
            {editing && (
              <button
                type="button"
                className="inline-flex items-center rounded-md border px-3 py-1.5 text-sm font-medium bg-background"
                onClick={cancelEdit}
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>

      {/* Table card */}
      <div className="rounded-xl border bg-card p-4 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-medium">Existing Anchors</h2>
        </div>

        {anchorsLoading && (
          <p className="text-sm text-muted-foreground">Loading anchors…</p>
        )}
        {anchorsError && (
          <p className="text-sm text-red-500">
            Error loading anchors: {(anchorsErrorObj as Error).message}
          </p>
        )}

        {!anchorsLoading && anchors && anchors.length === 0 && (
          <p className="text-sm text-muted-foreground">
            No anchors yet. Create the first one above.
          </p>
        )}

        {!anchorsLoading && anchors && anchors.length > 0 && (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead>
                <tr className="border-b text-xs uppercase text-muted-foreground">
                  <th className="px-2 py-2 text-left">Name</th>
                  <th className="px-2 py-2 text-left">Target</th>
                  <th className="px-2 py-2 text-left">Points</th>
                  <th className="px-2 py-2 text-left">CVSS Wt</th>
                  <th className="px-2 py-2 text-left">MITRE</th>
                  <th className="px-2 py-2 text-left">Created</th>
                  <th className="px-2 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {anchors.map((anchor) => (
                  <tr key={anchor.id} className="border-b last:border-0">
                    <td className="px-2 py-2 font-medium">{anchor.name}</td>
                    <td className="px-2 py-2">
                      {findTargetLabel(anchor.target_id)}
                    </td>
                    <td className="px-2 py-2">{anchor.points}</td>
                    <td className="px-2 py-2">
                      {anchor.cvss_weight ?? <span className="text-xs text-muted-foreground">–</span>}
                    </td>
                    <td className="px-2 py-2">
                      <div className="flex flex-col text-xs">
                        {anchor.mitre_technique_id && (
                          <span>{anchor.mitre_technique_id}</span>
                        )}
                        {anchor.mitre_tactic_id && (
                          <span className="text-muted-foreground">
                            {anchor.mitre_tactic_id}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-2 py-2 text-xs text-muted-foreground">
                      {new Date(anchor.created_at).toLocaleString()}
                    </td>
                    <td className="px-2 py-2 text-right space-x-2">
                      <button
                        className="text-xs underline"
                        onClick={() => startEdit(anchor)}
                      >
                        Edit
                      </button>
                      <button
                        className="text-xs text-red-600 underline"
                        disabled={deleteMutation.isPending}
                        onClick={() => deleteMutation.mutate(anchor.id)}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

