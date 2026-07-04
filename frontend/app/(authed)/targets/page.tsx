"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadTargets, canWriteTargets } from "@/lib/capabilities/targets";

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
import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";

import type { Target } from "@/lib/api/targets";
import type { DictionaryItem } from "@/lib/api/dictionaries";
import { Plus, Edit2, Trash2 } from "lucide-react";

/* ======================================================
 * Page
 * ====================================================== */

export default function TargetsPage() {
  const router = useRouter();
  const { capabilities } = useAppShell();

  const canRead = canReadTargets(capabilities);
  const canWrite = canWriteTargets(capabilities);
  const isWildcard = capabilities.includes("*");

  const [targets, setTargets] = useState<Target[]>([]);
  const [targetTypes, setTargetTypes] = useState<DictionaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Target | null>(null);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [targetType, setTargetType] = useState("");
  const [isActive, setIsActive] = useState(true);
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");

  /* --------------------------------------------------
   * Load targets + dictionary
   * -------------------------------------------------- */

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const [targetsData, typesData] = await Promise.all([
        api.listTargets(),
        api.targetTypes(),
      ]);
      setTargets(targetsData ?? []);
      setTargetTypes(typesData ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load targets");
    } finally {
      setLoading(false);
    }
  }, [canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  /* --------------------------------------------------
   * Dialog helpers
   * -------------------------------------------------- */

  function openCreate() {
    setEditing(null);
    setName("");
    setDescription("");
    setTargetType(targetTypes[0]?.id ?? "");
    setIsActive(true);
    setLatitude("");
    setLongitude("");
    setAdvancedOpen(false);
    setDialogOpen(true);
  }

  function openEdit(target: Target) {
    setEditing(target);
    setName(target.name);
    setDescription(target.description ?? "");
    setTargetType(target.target_type);
    setIsActive(target.is_active);
    setLatitude(target.latitude != null ? String(target.latitude) : "");
    setLongitude(target.longitude != null ? String(target.longitude) : "");
    setAdvancedOpen(false);
    setDialogOpen(true);
  }

  function isGlobalReadOnly(target: Target): boolean {
    return target.org_id === null && !isWildcard;
  }

  /* --------------------------------------------------
   * Save / Delete
   * -------------------------------------------------- */

  async function handleSave() {
    if (!canWrite || !name.trim() || !targetType) return;

    setSaving(true);
    setError(null);

    const payload = {
      name: name.trim(),
      description: description.trim() || null,
      target_type: targetType,
      is_active: isActive,
      latitude: latitude.trim() ? Number(latitude) : null,
      longitude: longitude.trim() ? Number(longitude) : null,
    };

    try {
      if (!editing) {
        const created = await api.createTarget(payload);
        setDialogOpen(false);
        router.push(`/targets/${created.id}`);
      } else {
        await api.updateTarget(editing.id, payload);
        setDialogOpen(false);
        await load();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(target: Target) {
    if (!canWrite || isGlobalReadOnly(target)) return;

    if (!confirm(`Delete target "${target.name}"? This cannot be undone.`)) {
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await api.deleteTarget(target.id);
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
        You do not have permission to view targets.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading targets…
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Targets</h1>

        <Button disabled={!canWrite} onClick={openCreate}>
          <Plus className="w-4 h-4 mr-1" />
          Create Target
        </Button>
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
              <th className="px-3 py-2 text-left">Type</th>
              <th className="px-3 py-2 text-left">Scope</th>
              <th className="px-3 py-2 text-left">Active</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {targets.map((t) => {
              const typeLabel =
                targetTypes.find((tt) => tt.id === t.target_type)?.label ??
                t.target_type;
              const readOnly = isGlobalReadOnly(t);

              return (
                <tr
                  key={t.id}
                  className="border-t hover:bg-muted/30 cursor-pointer"
                  onClick={() => router.push(`/targets/${t.id}`)}
                >
                  <td className="px-3 py-2">{t.name}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {typeLabel}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={
                        t.org_id === null
                          ? "rounded-full bg-muted px-2 py-0.5 text-xs"
                          : "rounded-full bg-primary/10 text-primary px-2 py-0.5 text-xs"
                      }
                      title={
                        t.org_id === null
                          ? "Global targets are managed by platform administrators"
                          : undefined
                      }
                    >
                      {t.org_id === null ? "Global" : "Org"}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {t.is_active ? "Active" : "Inactive"}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <div
                      className="flex justify-end gap-2"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Button
                        size="icon"
                        variant="ghost"
                        disabled={!canWrite || readOnly}
                        title={
                          readOnly
                            ? "Global targets are managed by platform administrators"
                            : undefined
                        }
                        onClick={() => openEdit(t)}
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>

                      <Button
                        size="icon"
                        variant="ghost"
                        disabled={!canWrite || readOnly}
                        title={
                          readOnly
                            ? "Global targets are managed by platform administrators"
                            : undefined
                        }
                        onClick={() => handleDelete(t)}
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    </div>
                  </td>
                </tr>
              );
            })}

            {targets.length === 0 && (
              <tr>
                <td
                  colSpan={5}
                  className="px-3 py-4 text-center text-muted-foreground"
                >
                  No targets found. Create one to get started.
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
              {editing ? "Edit Target" : "Create Target"}
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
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

            <div className="space-y-1">
              <Label>Target Type</Label>
              <Select value={targetType} onValueChange={setTargetType}>
                <SelectTrigger>
                  {targetTypes.find((tt) => tt.id === targetType)?.label ??
                    "Select type"}
                </SelectTrigger>
                <SelectContent>
                  {targetTypes.map((tt) => (
                    <SelectItem key={tt.id} value={tt.id}>
                      {tt.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="flex items-center justify-between">
              <Label>Active</Label>
              <Switch checked={isActive} onCheckedChange={setIsActive} />
            </div>

            <div className="pt-1">
              <button
                type="button"
                className="text-xs text-muted-foreground underline underline-offset-2"
                onClick={() => setAdvancedOpen((v) => !v)}
              >
                {advancedOpen ? "Hide advanced" : "Show advanced"}
              </button>

              {advancedOpen && (
                <div className="mt-2 space-y-3">
                  <p className="text-xs text-muted-foreground">
                    Optional geographic coordinates; not currently used by
                    scoring or infrastructure.
                  </p>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1">
                      <Label>Latitude</Label>
                      <Input
                        type="number"
                        value={latitude}
                        onChange={(e) => setLatitude(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <Label>Longitude</Label>
                      <Input
                        type="number"
                        value={longitude}
                        onChange={(e) => setLongitude(e.target.value)}
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleSave}
              disabled={saving || !name.trim() || !targetType}
            >
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
