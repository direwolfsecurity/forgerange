// frontend/app/admin/targets/page.tsx
"use client";

import { useState, useEffect } from "react";
import Link from "next/link";

import { useTargetTypesDictionary } from "@/lib/useDictionary";

import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";


import {
  targets,
  Target,
  CreateTargetPayload,
  UpdateTargetPayload,
} from "@/lib/api/targets";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

import {
  Plus,
  Edit2,
  Trash2,
  LayoutGrid,
  List as ListIcon,
  MapPin,
} from "lucide-react";

type ViewMode = "table" | "cards";

type TargetFormState = {
  name: string;
  target_type: string;
  description: string;
  latitude: string;
  longitude: string;
  is_active: boolean;
};

const defaultForm: TargetFormState = {
  name: "",
  target_type: "vm",
  description: "",
  latitude: "",
  longitude: "",
  is_active: true,
};

export default function TargetsPage() {
  const [targetsList, setTargetsList] = useState<Target[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Target | null>(null);
  const [form, setForm] = useState<TargetFormState>(defaultForm);
  const [saving, setSaving] = useState(false);

  const [viewMode, setViewMode] = useState<ViewMode>("table");

  // Dictionary hook
  const {
    items: targetTypeOptions,
    loading: targetTypesLoading,
  } = useTargetTypesDictionary();

  // ---------------------------------------------------------
  // Load targets
  // ---------------------------------------------------------
  const loadTargets = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await targets.list();
      setTargetsList(data);
    } catch (err: unknown) {
      console.error("Failed to load targets:", err);
      const msg =
        err instanceof Error ? err.message : "Failed to load targets";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const run = async () => {
      await loadTargets();
    };
    void run();
  }, []);

  // ---------------------------------------------------------
  // Dialog handlers
  // ---------------------------------------------------------
  const openCreateDialog = () => {
    setEditing(null);
    setForm(defaultForm);
    setDialogOpen(true);
  };

  const openEditDialog = (target: Target) => {
    setEditing(target);
    setForm({
      name: target.name,
      target_type: target.target_type,
      description: target.description ?? "",
      latitude:
        target.latitude !== null && target.latitude !== undefined
          ? String(target.latitude)
          : "",
      longitude:
        target.longitude !== null && target.longitude !== undefined
          ? String(target.longitude)
          : "",
      is_active: target.is_active,
    });
    setDialogOpen(true);
  };

  const handleFormChange = (
    field: keyof TargetFormState,
    value: string | boolean,
  ) => {
    setForm((prev) => ({
      ...prev,
      [field]: value,
    }));
  };

  // ---------------------------------------------------------
  // Save
  // ---------------------------------------------------------
  const handleSave = async () => {
    setSaving(true);
    setError(null);

    const lat =
      form.latitude.trim() === "" ? undefined : Number(form.latitude);
    const lon =
      form.longitude.trim() === "" ? undefined : Number(form.longitude);

    const payload: CreateTargetPayload | UpdateTargetPayload = {
      name: form.name.trim(),
      target_type: form.target_type.trim() || "vm",
      description: form.description.trim() || undefined,
      latitude: Number.isNaN(lat) ? undefined : lat,
      longitude: Number.isNaN(lon) ? undefined : lon,
      is_active: form.is_active,
    };

    try {
      if (editing) {
        await targets.update(editing.id, payload);
      } else {
        await targets.create(payload as CreateTargetPayload);
      }

      setDialogOpen(false);
      setEditing(null);
      setForm(defaultForm);
      await loadTargets();
    } catch (err: unknown) {
      console.error("Save target failed:", err);
      const msg =
        err instanceof Error ? err.message : "Failed to save target";
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  // ---------------------------------------------------------
  // Delete
  // ---------------------------------------------------------
  const handleDelete = async (targetRow: Target) => {
    if (
      !window.confirm(
        `Are you sure you want to delete target "${targetRow.name}"?`,
      )
    ) {
      return;
    }
    try {
      await targets.remove(targetRow.id);
      await loadTargets();
    } catch (err: unknown) {
      console.error("Delete target failed:", err);
      const msg =
        err instanceof Error ? err.message : "Failed to delete target";
      setError(msg);
    }
  };

  const renderLocation = (t: Target) => {
    if (t.latitude == null || t.longitude == null) return "—";
    return `${t.latitude.toFixed(4)}, ${t.longitude.toFixed(4)}`;
  };

  // ---------------------------------------------------------
  // UI
  // ---------------------------------------------------------
  return (
    <div className="p-8 space-y-6">
      {/* HEADER */}
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold">
            <span className="bg-fr-gradient bg-clip-text text-transparent">
              Targets
            </span>
          </h1>
          <p className="text-sm text-fr-text-muted">
            Manage all cyber range targets: VMs, containers, ICS endpoints,
            services, and more.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant={viewMode === "table" ? "default" : "outline"}
            size="icon"
            onClick={() => setViewMode("table")}
            aria-label="Table view"
          >
            <ListIcon className="w-4 h-4" />
          </Button>
          <Button
            variant={viewMode === "cards" ? "default" : "outline"}
            size="icon"
            onClick={() => setViewMode("cards")}
            aria-label="Card view"
          >
            <LayoutGrid className="w-4 h-4" />
          </Button>
          <Button onClick={openCreateDialog} className="ml-2">
            <Plus className="w-4 h-4 mr-2" />
            New Target
          </Button>
        </div>
      </div>

      {/* ERROR MESSAGE */}
      {error && (
        <div className="rounded-xl border border-red-600/40 bg-red-950/40 px-4 py-3 text-sm text-red-200">
          {error}
        </div>
      )}

      {/* TABLE OR CARD VIEW */}
      {loading ? (
        <p className="text-sm text-fr-text-muted">Loading targets…</p>
      ) : targetsList.length === 0 ? (
        <div className="border border-dashed rounded-2xl p-8 text-center text-sm text-fr-text-muted">
          No targets yet. Click{" "}
          <button
            type="button"
            className="underline decoration-dotted"
            onClick={openCreateDialog}
          >
            New Target
          </button>{" "}
          to create one.
        </div>
      ) : viewMode === "table" ? (
        <div className="rounded-2xl border border-fr-border bg-fr-surface">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Location</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-[160px] text-right">
                  Actions
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {targetsList.map((t) => (
                <TableRow key={t.id}>
                  <TableCell>
                    <div className="flex flex-col">
                      <span className="font-medium">{t.name}</span>
                      {t.description && (
                        <span className="text-xs text-fr-text-muted line-clamp-1">
                          {t.description}
                        </span>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline" className="uppercase text-[11px]">
                      {t.target_type}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <div className="inline-flex items-center gap-1 text-xs text-fr-text-muted">
                      <MapPin className="w-3 h-3" />
                      {renderLocation(t)}
                    </div>
                  </TableCell>
                  <TableCell>
                    {t.is_active ? (
                      <span className="text-xs rounded-full bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
                        Active
                      </span>
                    ) : (
                      <span className="text-xs rounded-full bg-slate-500/10 px-2 py-0.5 text-slate-300">
                        Inactive
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-2">
                      <Link href={`/admin/targets/${t.id}`}>
                        <Button variant="outline" size="sm">
                          Details
                        </Button>
                      </Link>
                      <Button
                        variant="outline"
                        size="icon"
                        onClick={() => openEditDialog(t)}
                      >
                        <Edit2 className="w-4 h-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => handleDelete(t)}
                      >
                        <Trash2 className="w-4 h-4 text-red-400" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        // CARD VIEW
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {targetsList.map((t) => (
            <Card
              key={t.id}
              className="border-fr-border bg-fr-surface flex flex-col justify-between"
            >
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">{t.name}</CardTitle>
                    {t.description && (
                      <p className="mt-1 text-xs text-fr-text-muted line-clamp-2">
                        {t.description}
                      </p>
                    )}
                  </div>
                  <Badge
                    variant="outline"
                    className="uppercase text-[10px] tracking-wide"
                  >
                    {t.target_type}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-fr-text-muted">
                <div className="flex items-center gap-1">
                  <MapPin className="w-3 h-3" />
                  <span>{renderLocation(t)}</span>
                </div>
                <div>
                  <span
                    className={
                      t.is_active
                        ? "inline-flex items-center rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300"
                        : "inline-flex items-center rounded-full bg-slate-500/10 px-2 py-0.5 text-[11px] text-slate-300"
                    }
                  >
                    {t.is_active ? "Active" : "Inactive"}
                  </span>
                </div>
                <div className="text-[10px]">
                  Created:{" "}
                  {new Date(t.created_at).toLocaleString(undefined, {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })}
                </div>
              </CardContent>
              <CardFooter className="flex justify-between gap-2">
                <Link href={`/admin/targets/${t.id}`} className="flex-1">
                  <Button variant="outline" size="sm" className="w-full">
                    Details
                  </Button>
                </Link>
                <Button
                  variant="outline"
                  size="icon"
                  onClick={() => openEditDialog(t)}
                >
                  <Edit2 className="w-4 h-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => handleDelete(t)}
                >
                  <Trash2 className="w-4 h-4 text-red-400" />
                </Button>
              </CardFooter>
            </Card>
          ))}
        </div>
      )}

      {/* CREATE / EDIT DIALOG */}
      <Dialog
        open={dialogOpen}
        onOpenChange={(open) => {
          setDialogOpen(open);
          if (!open) {
            setEditing(null);
            setForm(defaultForm);
          }
        }}
      >
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{editing ? "Edit Target" : "New Target"}</DialogTitle>
          </DialogHeader>

          <div className="space-y-4">
            {/* Name */}
            <div>
              <label className="text-xs font-medium block mb-1">Name</label>
              <Input
                value={form.name}
                onChange={(e) =>
                  handleFormChange("name", e.target.value)
                }
                placeholder="Hydro Control VM, PLC-1, DMZ Gateway…"
              />
            </div>

            {/* Target Type — DICTIONARY BACKED */}
            <div className="space-y-1">
              <label className="text-xs font-medium block">Target Type</label>

              {targetTypeOptions.length > 0 ? (
                <Select
                  value={form.target_type}
                  onValueChange={(value) =>
                    handleFormChange("target_type", value)
                  }
                >
                  <SelectTrigger>
                    {form.target_type ? (
                      <span>{form.target_type}</span>
                    ) : (
                      <span className="text-fr-text-muted">Select a target type</span>
                    )}
                  </SelectTrigger>

                  <SelectContent>
                    {targetTypeOptions.map((opt) => (
                      <SelectItem key={opt.id} value={opt.id}>
                        <div className="flex flex-col">
                          <span className="text-sm">{opt.label}</span>
                          {opt.description && (
                            <span className="text-[11px] text-fr-text-muted">
                              {opt.description}
                            </span>
                          )}
                        </div>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Input
                  value={form.target_type}
                  onChange={(e) =>
                    handleFormChange("target_type", e.target.value)
                  }
                  placeholder="vm, container, ics, sensor, service…"
                />
              )}

              {targetTypesLoading && (
                <p className="text-[11px] text-fr-text-muted">
                  Loading target types…
                </p>
              )}
            </div>

            {/* Description */}
            <div>
              <label className="text-xs font-medium block mb-1">
                Description
              </label>
              <Textarea
                rows={3}
                value={form.description}
                onChange={(e) =>
                  handleFormChange("description", e.target.value)
                }
                placeholder="Short description of what this target represents."
              />
            </div>

            {/* Location */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-medium block mb-1">
                  Latitude
                </label>
                <Input
                  value={form.latitude}
                  onChange={(e) =>
                    handleFormChange("latitude", e.target.value)
                  }
                  placeholder="eg. 40.0379"
                />
              </div>

              <div>
                <label className="text-xs font-medium block mb-1">
                  Longitude
                </label>
                <Input
                  value={form.longitude}
                  onChange={(e) =>
                    handleFormChange("longitude", e.target.value)
                  }
                  placeholder="-76.3055"
                />
              </div>
            </div>

            {/* Active toggle */}
            <div className="flex items-center justify-between">
              <span className="text-xs text-fr-text-muted">
                Target will be{" "}
                <span className="font-semibold">
                  {form.is_active ? "active" : "inactive"}
                </span>{" "}
                in exercises.
              </span>
              <Button
                type="button"
                variant={form.is_active ? "default" : "outline"}
                size="sm"
                onClick={() =>
                  handleFormChange("is_active", !form.is_active)
                }
              >
                {form.is_active ? "Set Inactive" : "Set Active"}
              </Button>
            </div>
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setDialogOpen(false);
                setEditing(null);
                setForm(defaultForm);
              }}
            >
              Cancel
            </Button>

            <Button
              type="button"
              onClick={handleSave}
              disabled={saving || !form.name.trim()}
            >
              {saving ? "Saving…" : editing ? "Save Changes" : "Create Target"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
