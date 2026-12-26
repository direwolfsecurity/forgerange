"use client";

// My account: who I am (handle, picture), my classes, and changing my own
// password. Every logged-in person can open it. My team is its own page
// (/team).

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { WHEN_LABEL, classDates, type MyClass } from "@/lib/api/classes";
import { useAppShell } from "@/components/shell/AppShellContext";
import { SectionHead } from "@/components/competition/SectionHead";
import { PasswordForm } from "@/components/account/PasswordForm";
import { PhoneCode } from "@/components/account/PhoneCode";
import { AvatarPicker } from "@/components/account/AvatarPicker";

export default function MyAccountPage() {
  const { me } = useAppShell();
  const [classes, setClasses] = useState<MyClass[]>([]);

  useEffect(() => {
    api
      .listMyClasses()
      .then((c) => setClasses(c ?? []))
      .catch(() => setClasses([]));
  }, []);

  return (
    <div className="p-6 space-y-8 max-w-6xl">
      <div>
        <h1 className="text-2xl font-semibold">My account</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Signed in as <span className="font-comp-mono">{me.username}</span>
        </p>
      </div>

      <section className="space-y-3">
        <SectionHead label="Profile" />
        <div className="space-y-1">
          <p className="text-xs uppercase tracking-wide text-comp-text-dim">Handle</p>
          <p className="font-comp-mono text-lg">{me.username}</p>
          <p className="text-xs text-comp-text-dim">
            Your handle is fixed: your scores and history are kept under it. Ask your teacher if
            it has to change.
          </p>
        </div>
        <AvatarPicker username={me.username} avatarUrl={me.avatar_url} />
      </section>

      {classes.length > 0 && (
        <section className="space-y-3">
          <SectionHead label="My classes" count={classes.length} />
          <ul className="space-y-1 text-sm">
            {classes.map((c) => (
              <li key={c.id} className={c.when === "past" ? "text-comp-text-dim" : ""}>
                <span className="font-medium">{c.name}</span>
                <span className="text-comp-text-dim">
                  {" "}
                  · {classDates(c)} · {WHEN_LABEL[c.when]}
                  {c.my_role === "instructor" ? " · you teach it" : c.instructors.length
                      ? ` · ${c.instructors.length === 1 ? "Teacher" : "Teachers"}: ${c.instructors.join(", ")}`
                      : ""}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="space-y-3">
        <SectionHead label="Password" />
        <PasswordForm />
      </section>

      <PhoneCode />
    </div>
  );
}
