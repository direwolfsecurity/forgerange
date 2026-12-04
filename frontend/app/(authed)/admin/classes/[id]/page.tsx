"use client";

// One class: its dates, instructors, students and teams. Editing is shown
// only when the backend says this person may change the class (can_manage:
// a super admin or one of the class's own instructors).

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { api } from "@/lib/api";
import {
  WHEN_LABEL,
  classDates,
  type ClassCandidates,
  type ClassPerson,
  type SchoolClassDetail,
} from "@/lib/api/classes";
import { PersonPicture } from "@/components/account/AvatarPicker";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ArrowLeft, Edit2, Trash2, Users } from "lucide-react";

import { ClassFormDialog } from "../_components/ClassFormDialog";
import { PickList } from "../_components/PickList";

const TEACHING = new Set(["instructor", "admin", "super_admin"]);

type Picking = "students" | "instructors" | "teams" | null;

function People({ people, empty }: { people: ClassPerson[]; empty: string }) {
  if (!people.length) return <p className="text-sm text-muted-foreground">{empty}</p>;
  return (
    <ul className="flex flex-wrap gap-2">
      {people.map((p) => (
        <li key={p.id} className="flex items-center gap-2 rounded-md border px-2 py-1 text-sm">
          <PersonPicture username={p.username} avatarUrl={p.avatar_url} size={22} />
          {p.username}
        </li>
      ))}
    </ul>
  );
}

export default function ClassPage() {
  const id = useParams().id as string;
  const router = useRouter();

  const [klass, setKlass] = useState<SchoolClassDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editOpen, setEditOpen] = useState(false);

  const [picking, setPicking] = useState<Picking>(null);
  const [candidates, setCandidates] = useState<ClassCandidates | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [pickError, setPickError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setKlass(await api.getClass(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the class");
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function openPicker(which: Exclude<Picking, null>) {
    if (!klass) return;
    setPickError(null);
    try {
      setCandidates(await api.getClassCandidates(klass.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the school's people");
      return;
    }
    const current =
      which === "students"
        ? klass.students.map((p) => p.id)
        : which === "instructors"
          ? klass.instructor_people.map((p) => p.id)
          : klass.teams.map((t) => t.id);
    setChosen(new Set(current));
    setPicking(which);
  }

  const items = useMemo(() => {
    if (!candidates || !picking) return [];
    if (picking === "teams") {
      return candidates.teams.map((t) => ({
        id: t.id,
        label: t.name,
        note: t.class_id && t.class_id !== klass?.id ? `in ${t.class_name}` : null,
      }));
    }
    const people =
      picking === "instructors"
        ? candidates.people.filter((p) => TEACHING.has(p.role))
        : candidates.people.filter((p) => !TEACHING.has(p.role) || chosen.has(p.id));
    return people.map((p) => ({ id: p.id, label: p.username, note: p.role === "player" ? null : p.role }));
  }, [candidates, picking, chosen, klass?.id]);

  async function savePick() {
    if (!klass || !picking) return;
    setSaving(true);
    setPickError(null);
    try {
      const ids = [...chosen];
      let next: SchoolClassDetail;
      if (picking === "teams") next = await api.setClassTeams(klass.id, ids);
      else if (picking === "students")
        next = await api.setClassMembers(klass.id, ids, klass.instructor_people.map((p) => p.id));
      else next = await api.setClassMembers(klass.id, klass.students.map((p) => p.id), ids);
      setKlass(next);
      setPicking(null);
    } catch (err) {
      setPickError(err instanceof Error ? err.message.replace(/^API error \d+: /, "") : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!klass) return;
    if (!confirm(`Delete the class "${klass.name}"? Its students and teams stay; they just leave the class.`)) return;
    try {
      await api.deleteClass(klass.id);
      router.push("/admin/classes");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete");
    }
  }

  if (error && !klass) return <div className="p-6 text-sm text-destructive">{error}</div>;
  if (!klass) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>;
  const manage = klass.can_manage;

  return (
    <div className="p-6 space-y-6 max-w-5xl">
      <Link href="/admin/classes" className="inline-flex items-center text-sm text-muted-foreground hover:underline">
        <ArrowLeft className="w-4 h-4 mr-1" /> Classes
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{klass.name}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {classDates(klass)} · {WHEN_LABEL[klass.when]}
          </p>
          {klass.notes && <p className="mt-2 text-sm whitespace-pre-wrap max-w-2xl">{klass.notes}</p>}
          {!manage && (
            <p className="mt-2 text-xs text-muted-foreground">
              Only this class&apos;s instructors or a super admin can change it.
            </p>
          )}
        </div>
        {manage && (
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setEditOpen(true)}>
              <Edit2 className="w-4 h-4 mr-1" /> Edit
            </Button>
            <Button variant="outline" onClick={() => void remove()}>
              <Trash2 className="w-4 h-4 mr-1" /> Delete
            </Button>
          </div>
        )}
      </div>

      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>}

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Instructors</h2>
          {manage && (
            <Button size="sm" variant="outline" onClick={() => void openPicker("instructors")}>
              <Users className="w-4 h-4 mr-1" /> Choose
            </Button>
          )}
        </div>
        <People people={klass.instructor_people} empty="No instructor yet." />
      </section>

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Students ({klass.students.length})</h2>
          {manage && (
            <Button size="sm" variant="outline" onClick={() => void openPicker("students")}>
              <Users className="w-4 h-4 mr-1" /> Choose
            </Button>
          )}
        </div>
        <People people={klass.students} empty="No students yet. Choose them here, add a team (its players come with it), or add a class column to the roster import." />
      </section>

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Teams ({klass.teams.length})</h2>
          {manage && (
            <Button size="sm" variant="outline" onClick={() => void openPicker("teams")}>
              <Users className="w-4 h-4 mr-1" /> Choose
            </Button>
          )}
        </div>
        {klass.teams.length ? (
          <ul className="flex flex-wrap gap-2">
            {klass.teams.map((t) => (
              <li key={t.id}>
                <Link href={`/admin/teams/${t.id}/members`} className="rounded-md border px-2 py-1 text-sm hover:underline">
                  {t.name}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">No teams yet. A team is in one class at a time, and its players become students of the class.</p>
        )}
      </section>

      <ClassFormDialog
        open={editOpen}
        onOpenChange={setEditOpen}
        editing={klass}
        orgs={[]}
        onSaved={() => void load()}
      />

      <Dialog open={picking !== null} onOpenChange={(o) => !o && setPicking(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>
              {picking === "teams" ? "Teams in" : picking === "instructors" ? "Instructors of" : "Students in"}{" "}
              {klass.name}
            </DialogTitle>
          </DialogHeader>
          {picking === "teams" && (
            <p className="text-sm text-muted-foreground">
              A team is in one class. Ticking a team from another class moves it here.
            </p>
          )}
          <PickList items={items} chosen={chosen} onChange={setChosen} />
          {pickError && <p className="text-sm text-destructive">{pickError}</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setPicking(null)} disabled={saving}>
              Cancel
            </Button>
            <Button onClick={() => void savePick()} disabled={saving}>
              {saving ? "Saving…" : "Save"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
