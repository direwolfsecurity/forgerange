"use client";

// Learning progress: each student against each activity in Learn. A cell
// shows the best score, the latest score and how many tries. Pick a class
// to see just its students.

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { SchoolClass } from "@/lib/api/classes";
import { itemCount, type LearnProgress, type ProgressCell } from "@/lib/api/learn";
import { PersonPicture } from "@/components/account/AvatarPicker";

function Cell({ cell }: { cell: ProgressCell }) {
  if (!cell.started) return <span className="text-muted-foreground">—</span>;
  if (!cell.done) return <span className="text-muted-foreground">started</span>;
  return (
    <span title={`Best ${cell.best}%, latest ${cell.latest}%, ${cell.tries} tries`}>
      <span className="font-medium">{cell.best}%</span>
      <span className="text-xs text-muted-foreground">
        {" "}
        last {cell.latest}% · {cell.tries}×
      </span>
    </span>
  );
}

export default function LearnProgressPage() {
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [classId, setClassId] = useState("");
  const [data, setData] = useState<LearnProgress | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listClasses()
      .then((c) => setClasses(c ?? []))
      .catch(() => setClasses([]));
  }, []);

  useEffect(() => {
    setData(null);
    api
      .getLearnProgress(classId || undefined)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load progress"));
  }, [classId]);

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Learning progress</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            Each student&apos;s best and latest score on every activity under Learn, and how many times they tried.
            Students can redo an activity as often as they like.
          </p>
        </div>
        <select
          className="h-9 rounded-md border bg-background px-2 text-sm"
          value={classId}
          onChange={(e) => setClassId(e.target.value)}
        >
          <option value="">All players in the school</option>
          {classes.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>}
      {!data && !error && <p className="text-sm text-muted-foreground">Loading…</p>}
      {data && data.packs.length === 0 && (
        <p className="text-sm text-muted-foreground">No activities yet. Load some in the Content library.</p>
      )}
      {data && data.packs.length > 0 && data.students.length === 0 && (
        <p className="text-sm text-muted-foreground">No students {classId ? "in this class" : "yet"}.</p>
      )}

      {data && data.packs.length > 0 && data.students.length > 0 && (
        <div className="rounded-md border overflow-x-auto">
          <table className="text-sm">
            <thead className="bg-muted/40 text-left">
              <tr>
                <th className="px-3 py-2 sticky left-0 bg-muted/40">Student</th>
                {data.packs.map((p) => (
                  <th key={p.id} className="px-3 py-2 whitespace-nowrap">
                    {p.title}
                    <span className="block text-xs font-normal text-muted-foreground">{itemCount(p.type, p.items)}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.students.map((s) => (
                <tr key={s.user_id} className="border-t">
                  <td className="px-3 py-2 sticky left-0 bg-background">
                    <span className="flex items-center gap-2 whitespace-nowrap">
                      <PersonPicture username={s.username} avatarUrl={s.avatar_url} size={22} />
                      {s.username}
                    </span>
                  </td>
                  {s.cells.map((c) => (
                    <td key={c.pack_id} className="px-3 py-2 whitespace-nowrap">
                      <Cell cell={c} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
