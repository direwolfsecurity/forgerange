"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { api } from "@/lib/api";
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
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import type { AnchorAuthoringOut } from "@/lib/api/types/anchorsAuthoring";
import type { AnchorContextRequirementOut } from "@/lib/api/types/anchorsAuthoring";
import type { TargetInstance } from "@/lib/api/targetInstances";
import type { SkillCatalogOut } from "@/lib/api/skills";
import type { DictionaryItem } from "@/lib/api/dictionaries";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";

function looksLikeIri(value: string): boolean {
  const v = value.trim();
  if (!v) return false;
  return v.includes("://") || /^[a-z][a-z0-9+.-]*:/i.test(v);
}

export default function AnchorDetailPage() {
  const params = useParams();
  const router = useRouter();
  const experienceId = params.experienceID as string;
  const anchorId = params.anchorId as string;

  const { capabilities } = useAppShell();
  const canRead = canReadAnchors(capabilities);
  const canWrite = canWriteAnchors(capabilities);

  const [anchor, setAnchor] = useState<AnchorAuthoringOut | null>(null);
  const [isLocked, setIsLocked] = useState(false);
  const [targetInstances, setTargetInstances] = useState<TargetInstance[]>([]);
  const [skills, setSkills] = useState<SkillCatalogOut[]>([]);
  const [dreyfusLevels, setDreyfusLevels] = useState<DictionaryItem[]>([]);
  const [contextRequirements, setContextRequirements] = useState<
    AnchorContextRequirementOut[]
  >([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const writable = canWrite && !isLocked;

  /* --------------------------------------------------
   * Rule dialog state
   * -------------------------------------------------- */
  const [ruleDialogOpen, setRuleDialogOpen] = useState(false);
  const [verbIri, setVerbIri] = useState("");
  const [objectIriPrefix, setObjectIriPrefix] = useState("");
  const [requireTargetInstance, setRequireTargetInstance] = useState(false);
  const [targetInstanceId, setTargetInstanceId] = useState("");
  const [ruleError, setRuleError] = useState<string | null>(null);

  /* --------------------------------------------------
   * Context requirement dialog state
   * -------------------------------------------------- */
  const [reqDialogOpen, setReqDialogOpen] = useState(false);
  const [skillId, setSkillId] = useState("");
  const [dreyfusLevel, setDreyfusLevel] = useState("");
  const [minInstructionScaffolding, setMinInstructionScaffolding] =
    useState("");
  const [minEnvironmentAmbiguity, setMinEnvironmentAmbiguity] = useState("");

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
      const [
        anchorsData,
        experienceData,
        targetInstancesData,
        skillsData,
        dreyfusLevelsData,
        contextRequirementsData,
      ] = await Promise.all([
        api.listForExperience(experienceId),
        api.get(experienceId),
        api.listTargetInstances({ experience_id: experienceId }),
        api.listCatalog(),
        api.dreyfusLevels(),
        api.listContextRequirements(anchorId),
      ]);

      const found = (anchorsData ?? []).find((a) => a.id === anchorId) ?? null;
      setAnchor(found);
      setIsLocked(experienceData?.lifecycle_state === "operational");
      setTargetInstances(targetInstancesData ?? []);
      setSkills(skillsData ?? []);
      setDreyfusLevels(dreyfusLevelsData ?? []);
      setContextRequirements(contextRequirementsData ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load anchor");
    } finally {
      setLoading(false);
    }
  }, [experienceId, anchorId, canRead]);

  useEffect(() => {
    void load();
  }, [load]);

  /* --------------------------------------------------
   * Rules
   * -------------------------------------------------- */

  function openAddRule() {
    setVerbIri("");
    setObjectIriPrefix("");
    setRequireTargetInstance(false);
    setTargetInstanceId("");
    setRuleError(null);
    setRuleDialogOpen(true);
  }

  async function handleAddRule() {
    if (!looksLikeIri(verbIri)) {
      setRuleError("Verb IRI must be a non-empty, valid-looking IRI.");
      return;
    }
    if (!looksLikeIri(objectIriPrefix)) {
      setRuleError("Object IRI prefix must be a non-empty, valid-looking IRI.");
      return;
    }
    if (requireTargetInstance && !targetInstanceId) {
      setRuleError(
        "Select a target instance, or uncheck 'require target instance'."
      );
      return;
    }
    setRuleError(null);
    setSaving(true);
    setError(null);

    try {
      await api.addRule(anchorId, {
        match_verb_iri: verbIri.trim(),
        match_object_iri_prefix: objectIriPrefix.trim(),
        target_instance_id: targetInstanceId || null,
        require_target_instance_id: requireTargetInstance,
      });
      setRuleDialogOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add rule");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteRule(ruleId: string) {
    if (!confirm("Remove this rule from the anchor?")) return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteRule(ruleId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove rule");
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Context requirements
   * -------------------------------------------------- */

  function openAddRequirement() {
    setSkillId(skills[0]?.id ?? "");
    setDreyfusLevel(dreyfusLevels[0]?.id ?? "");
    setMinInstructionScaffolding("");
    setMinEnvironmentAmbiguity("");
    setReqDialogOpen(true);
  }

  async function handleAddRequirement() {
    if (
      !skillId ||
      !dreyfusLevel ||
      !minInstructionScaffolding.trim() ||
      !minEnvironmentAmbiguity.trim()
    ) {
      return;
    }

    setSaving(true);
    setError(null);

    try {
      await api.addContextRequirement(anchorId, {
        skill_id: skillId,
        dreyfus_level: dreyfusLevel,
        min_instruction_scaffolding: minInstructionScaffolding.trim(),
        min_environment_ambiguity: minEnvironmentAmbiguity.trim(),
      });
      setReqDialogOpen(false);
      const updated = await api.listContextRequirements(anchorId);
      setContextRequirements(updated ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to add context requirement"
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteRequirement(requirementId: string) {
    if (!confirm("Remove this context requirement?")) return;

    setSaving(true);
    setError(null);

    try {
      await api.deleteContextRequirement(requirementId);
      const updated = await api.listContextRequirements(anchorId);
      setContextRequirements(updated ?? []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to remove context requirement"
      );
    } finally {
      setSaving(false);
    }
  }

  /* --------------------------------------------------
   * Guards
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
        Loading anchor…
      </div>
    );
  }

  if (!anchor) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Anchor not found.
      </div>
    );
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <div className="p-6 space-y-6">
      <div>
        <button
          className="text-sm text-muted-foreground hover:underline flex items-center gap-1"
          onClick={() =>
            router.push(`/admin/experiences/${experienceId}/anchors`)
          }
        >
          <ArrowLeft className="w-4 h-4" />
          Back to anchors
        </button>

        <div className="mt-2 flex items-center gap-3">
          <h1 className="text-2xl font-semibold">{anchor.name}</h1>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs">
            {anchor.key}
          </span>
        </div>
        {anchor.description && (
          <p className="text-sm text-muted-foreground mt-1">
            {anchor.description}
          </p>
        )}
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

      {/* Rules */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">Rules</h2>
          <Button size="sm" disabled={!writable} onClick={openAddRule}>
            <Plus className="w-4 h-4 mr-1" />
            Add Rule
          </Button>
        </div>

        <div className="rounded-md border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Verb IRI</TableHead>
                <TableHead>Object IRI Prefix</TableHead>
                <TableHead>Target Instance</TableHead>
                <TableHead>Required</TableHead>
                {writable && <TableHead className="w-[40px]" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {anchor.rules.map((rule) => {
                const ti = targetInstances.find(
                  (t) => t.id === rule.target_instance_id
                );
                return (
                  <TableRow key={rule.id}>
                    <TableCell className="font-mono text-xs">
                      {rule.match_verb_iri ?? "—"}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {rule.match_object_iri_prefix ?? "—"}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {rule.target_instance_id
                        ? ti?.target_template_id ?? rule.target_instance_id
                        : "—"}
                    </TableCell>
                    <TableCell>
                      {rule.require_target_instance_id ? "Yes" : "No"}
                    </TableCell>
                    {writable && (
                      <TableCell>
                        <Button
                          size="icon"
                          variant="ghost"
                          onClick={() => handleDeleteRule(rule.id)}
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}

              {anchor.rules.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="py-6 text-center text-sm text-muted-foreground"
                  >
                    No rules defined. An anchor needs at least one rule to
                    count as measurable evidence.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </section>

      {/* Context Requirements */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium">Context Requirements</h2>
          <Button size="sm" disabled={!writable} onClick={openAddRequirement}>
            <Plus className="w-4 h-4 mr-1" />
            Add Requirement
          </Button>
        </div>

        <div className="rounded-md border overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Skill</TableHead>
                <TableHead>Dreyfus Level</TableHead>
                <TableHead>Min. Instruction Scaffolding</TableHead>
                <TableHead>Min. Environment Ambiguity</TableHead>
                {writable && <TableHead className="w-[40px]" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {contextRequirements.map((req) => {
                const skill = skills.find((s) => s.id === req.skill_id);
                return (
                  <TableRow key={req.id}>
                    <TableCell>{skill?.name ?? req.skill_id}</TableCell>
                    <TableCell className="text-muted-foreground">
                      {req.dreyfus_level}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {req.min_instruction_scaffolding}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {req.min_environment_ambiguity}
                    </TableCell>
                    {writable && (
                      <TableCell>
                        <Button
                          size="icon"
                          variant="ghost"
                          onClick={() => handleDeleteRequirement(req.id)}
                        >
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}

              {contextRequirements.length === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="py-6 text-center text-sm text-muted-foreground"
                  >
                    No context requirements defined.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </section>

      {/* Add Rule Dialog */}
      <Dialog open={ruleDialogOpen} onOpenChange={setRuleDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add Rule</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Verb IRI</Label>
              <Input
                value={verbIri}
                onChange={(e) => setVerbIri(e.target.value)}
                placeholder="https://example.org/verbs/captured"
              />
            </div>

            <div className="space-y-1">
              <Label>Object IRI Prefix</Label>
              <Input
                value={objectIriPrefix}
                onChange={(e) => setObjectIriPrefix(e.target.value)}
                placeholder="https://example.org/targets/"
              />
            </div>

            <div className="space-y-1">
              <Label>Target Instance (optional)</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={targetInstanceId}
                onChange={(e) => setTargetInstanceId(e.target.value)}
              >
                <option value="">None</option>
                {targetInstances.map((ti) => (
                  <option key={ti.id} value={ti.id}>
                    {ti.target_template_id} ({ti.id.slice(0, 8)})
                  </option>
                ))}
              </select>
            </div>

            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={requireTargetInstance}
                onChange={(e) => setRequireTargetInstance(e.target.checked)}
              />
              Require target instance
            </label>

            {ruleError && (
              <p className="text-xs text-destructive">{ruleError}</p>
            )}
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setRuleDialogOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleAddRule} disabled={saving}>
              Add
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Add Context Requirement Dialog */}
      <Dialog open={reqDialogOpen} onOpenChange={setReqDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add Context Requirement</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div className="space-y-1">
              <Label>Skill</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={skillId}
                onChange={(e) => setSkillId(e.target.value)}
              >
                {skills.length === 0 && <option value="">No skills defined</option>}
                {skills.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Dreyfus Level</Label>
              <select
                className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                value={dreyfusLevel}
                onChange={(e) => setDreyfusLevel(e.target.value)}
              >
                {dreyfusLevels.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label>Min. Instruction Scaffolding</Label>
              <Input
                value={minInstructionScaffolding}
                onChange={(e) => setMinInstructionScaffolding(e.target.value)}
                placeholder="e.g. explicit"
              />
              <p className="text-xs text-muted-foreground">
                Free text — compared lexicographically at evaluation time, so
                use consistent values across requirements for the same skill.
              </p>
            </div>

            <div className="space-y-1">
              <Label>Min. Environment Ambiguity</Label>
              <Input
                value={minEnvironmentAmbiguity}
                onChange={(e) => setMinEnvironmentAmbiguity(e.target.value)}
                placeholder="e.g. low"
              />
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setReqDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleAddRequirement}
              disabled={
                saving ||
                !skillId ||
                !dreyfusLevel ||
                !minInstructionScaffolding.trim() ||
                !minEnvironmentAmbiguity.trim()
              }
            >
              Add
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
