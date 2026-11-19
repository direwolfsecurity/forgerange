"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { frameworksApi } from "@/lib/api/frameworks";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadAnchors, canWriteAnchors } from "@/lib/capabilities/anchors";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";

import type {
  AnchorAuthoringOut,
  AnchorClaimSpec,
  AnchorClaimType,
  AnchorVisibility,
} from "@/lib/api/types/anchorsAuthoring";
import type { ExperienceOut } from "@/lib/api/experiences";
import type { FrameworkOut } from "@/lib/api/frameworks";
import type { DimensionForExperience } from "@/lib/api/dimensions";
import { Plus, Edit2, Trash2, ArrowLeft } from "lucide-react";

/* ======================================================
 * Page
 * ====================================================== */

export default function ExperienceAnchorsPage() {
  const params = useParams();
  const router = useRouter();
  const experienceId = params.experienceID as string;

  const { capabilities } = useAppShell();
  const canRead = canReadAnchors(capabilities);
  const canWrite = canWriteAnchors(capabilities);

  const [anchors, setAnchors] = useState<AnchorAuthoringOut[]>([]);
  const [experience, setExperience] = useState<ExperienceOut | null>(null);
  const [frameworks, setFrameworks] = useState<FrameworkOut[]>([]);
  const [dimensions, setDimensions] = useState<DimensionForExperience[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<AnchorAuthoringOut | null>(null);

  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [frameworkId, setFrameworkId] = useState("");
  const [dimensionKey, setDimensionKey] = useState("");
  // Player-facing (PROVISIONAL; docs/anchor_play_slice_plan.md)
  const [prompt, setPrompt] = useState("");
  const [claimType, setClaimType] = useState<AnchorClaimType>("observed");
  const [answerMode, setAnswerMode] = useState<"exact" | "regex">("exact");
  const [answers, setAnswers] = useState("");
  const [visibility, setVisibility] = useState<AnchorVisibility>("listed");
  const [revealReason, setRevealReason] = useState("");

  const isLocked = experience?.lifecycle_state === "operational";
  const writable = canWrite && !isLocked;

  /* --------------------------------------------------
   * Load
   * -------------------------------------------------- */

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const [anchorsData, experienceData, frameworksData, dimensionsData] =
        await Promise.all([
          api.listForExperience(experienceId),
          api.get(experienceId),
          frameworksApi.list(),
          api.listAll(),
        ]);
      setAnchors(anchorsData ?? []);
      setExperience(experienceData);
      setFrameworks(frameworksData ?? []);
      setDimensions(dimensionsData ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load anchors");
    } finally {
      setLoading(false);
    }
  }, [experienceId, canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  /* --------------------------------------------------
   * Dialog helpers
   * -------------------------------------------------- */

  function openCreate() {
    setEditing(null);
    setKey("");
    setName("");
    setDescription("");
    setEnabled(true);
    setFrameworkId("");
    setDimensionKey("");
    setPrompt("");
    setClaimType("observed");
    setAnswerMode("exact");
    setAnswers("");
    setVisibility("listed");
    setRevealReason("");
    setDialogOpen(true);
  }

  function openEdit(anchor: AnchorAuthoringOut) {
    setEditing(anchor);
    setKey(anchor.key);
    setName(anchor.name);
    setDescription(anchor.description ?? "");
    setEnabled(anchor.enabled);
    setFrameworkId(anchor.framework_id ?? "");
    setDimensionKey(anchor.dimension_key ?? "");
    setPrompt(anchor.prompt ?? "");
    setClaimType(anchor.claim_type ?? "observed");
    setAnswerMode(anchor.claim_spec?.mode ?? "exact");
    setAnswers((anchor.claim_spec?.accepted ?? []).join("\n"));
    setVisibility(anchor.visibility ?? "listed");
    setRevealReason(anchor.reveal_reason ?? "");
    setDialogOpen(true);
  }

  /* --------------------------------------------------
   * Save / Delete
   * -------------------------------------------------- */

  function playFields() {
    const claim_spec: AnchorClaimSpec =
      claimType === "answer"
        ? {
            mode: answerMode,
            accepted: answers
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean),
          }
        : {};
    return {
      prompt: prompt.trim() || null,
      claim_type: claimType,
      claim_spec,
      visibility,
      reveal_reason: visibility === "listed" ? null : revealReason.trim() || null,
    };
  }

  async function handleSave() {
    if (!writable || !name.trim() || (!editing && !key.trim())) return;

    setSaving(true);
    setError(null);

    try {
      if (!editing) {
        await api.createAnchor({
          experience_id: experienceId,
          key: key.trim(),
          name: name.trim(),
          description: description.trim() || null,
          enabled,
          framework_id: frameworkId || null,
          dimension_key: dimensionKey || null,
          ...playFields(),
        });
      } else {
        await api.updateAnchor(editing.id, {
          name: name.trim(),
          description: description.trim() || null,
          enabled,
          framework_id: frameworkId || null,
          dimension_key: dimensionKey || null,
          ...playFields(),
        });
      }

      setDialogOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(anchor: AnchorAuthoringOut) {
    if (!writable) return;

    if (
      !confirm(
        `Delete anchor "${anchor.name}"? This removes its rules and context requirements too.`
      )
    ) {
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await api.deleteAnchor(anchor.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view anchors.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading anchors…
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <button
          className="text-sm text-muted-foreground hover:underline flex items-center gap-1"
          onClick={() => router.push(`/admin/experiences/${experienceId}`)}
        >
          <ArrowLeft className="w-4 h-4" />
          Back to experience
        </button>

        <div className="mt-2 flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold">Anchors</h1>
            <p className="text-sm text-muted-foreground">
              Experience: {experience?.name}
            </p>
          </div>

          <Button disabled={!writable} onClick={openCreate}>
            <Plus className="w-4 h-4 mr-1" />
            Create Anchor
          </Button>
        </div>

        {isLocked && (
          <p className="mt-2 text-xs text-amber-600">
            Operational experiences are locked for editing.
          </p>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Name</th>
              <th className="px-3 py-2 text-left">Key</th>
              <th className="px-3 py-2 text-left">Framework</th>
              <th className="px-3 py-2 text-left">Dimension</th>
              <th className="px-3 py-2 text-left">Rules</th>
              <th className="px-3 py-2 text-left">Enabled</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {anchors.map((a) => {
              const framework = frameworks.find((f) => f.id === a.framework_id);
              return (
                <tr
                  key={a.id}
                  className="border-t hover:bg-muted/30 cursor-pointer"
                  onClick={() =>
                    router.push(
                      `/admin/experiences/${experienceId}/anchors/${a.id}`
                    )
                  }
                >
                  <td className="px-3 py-2">{a.name}</td>
                  <td className="px-3 py-2 text-muted-foreground">{a.key}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {framework?.name ?? "—"}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {a.dimension_key ?? "—"}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {a.rules.length}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {a.enabled ? "Yes" : "No"}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <div
                      className="flex justify-end gap-2"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button
                        size="icon"
                        variant="ghost"
                        disabled={!writable}
                        onClick={() => openEdit(a)}
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        disabled={!writable}
                        onClick={() => handleDelete(a)}
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            })}

            {anchors.length === 0 && (
              <tr>
                <td
                  colSpan={7}
                  className="px-3 py-4 text-center text-muted-foreground"
                >
                  No anchors found. Create one to get started.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Dialog */}
      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>
              {editing ? "Edit Anchor" : "Create Anchor"}
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Key</Label>
              <Input
                value={key}
                onChange={(e) => setKey(e.target.value)}
                disabled={!!editing}
              />
              {editing && (
                <p className="text-xs text-muted-foreground">
                  Key is immutable once created.
                </p>
              )}
            </div>

            <div className="space-y-1">
              <Label>Name</Label>
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </div>

            <div className="space-y-1">
              <Label>Description</Label>
              <Textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={3}
              />
            </div>

            <div className="space-y-3 rounded-md border p-3">
              <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Player-facing (provisional)
              </p>

              <div className="space-y-1">
                <Label>Prompt (what the player sees)</Label>
                <Textarea
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  rows={2}
                />
              </div>

              <div className="space-y-1">
                <Label>Claim type</Label>
                <select
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={claimType}
                  onChange={(e) => {
                    const next = e.target.value as AnchorClaimType;
                    setClaimType(next);
                    // A hidden anchor cannot be typed into.
                    if (next === "answer" && visibility !== "listed") {
                      setVisibility("listed");
                    }
                  }}
                >
                  <option value="observed">Observed only (no input)</option>
                  <option value="flag">Flag (found, then submitted)</option>
                  <option value="answer">Typed answer</option>
                </select>
              </div>

              {claimType === "answer" && (
                <>
                  <div className="space-y-1">
                    <Label>Matching</Label>
                    <select
                      className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                      value={answerMode}
                      onChange={(e) =>
                        setAnswerMode(e.target.value as "exact" | "regex")
                      }
                    >
                      <option value="exact">Exact (ignores case and spacing)</option>
                      <option value="regex">Pattern (RE2; full match)</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <Label>Accepted answers (one per line)</Label>
                    <Textarea
                      value={answers}
                      onChange={(e) => setAnswers(e.target.value)}
                      rows={3}
                    />
                  </div>
                </>
              )}

              <div className="space-y-1">
                <Label>Visibility</Label>
                <select
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={visibility}
                  onChange={(e) =>
                    setVisibility(e.target.value as AnchorVisibility)
                  }
                >
                  <option value="listed">Listed</option>
                  <option value="hidden_until_earned" disabled={claimType === "answer"}>
                    Hidden until earned
                  </option>
                  <option value="hidden_until_debrief" disabled={claimType === "answer"}>
                    Hidden until debrief
                  </option>
                </select>
              </div>

              {visibility !== "listed" && (
                <div className="space-y-1">
                  <Label>Why it is hidden (shown when revealed)</Label>
                  <Textarea
                    value={revealReason}
                    onChange={(e) => setRevealReason(e.target.value)}
                    rows={2}
                  />
                </div>
              )}
            </div>

            <div className="flex items-center justify-between">
              <Label>Enabled</Label>
              <Switch checked={enabled} onCheckedChange={setEnabled} />
            </div>

            <div className="space-y-1">
              <Label>Framework (optional)</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={frameworkId}
                onChange={(e) => setFrameworkId(e.target.value)}
              >
                <option value="">None</option>
                {frameworks.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Dimension (optional)</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={dimensionKey}
                onChange={(e) => setDimensionKey(e.target.value)}
              >
                <option value="">None</option>
                {dimensions.map((d) => (
                  <option key={d.key} value={d.key}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleSave}
              disabled={saving || !name.trim() || (!editing && !key.trim())}
            >
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
