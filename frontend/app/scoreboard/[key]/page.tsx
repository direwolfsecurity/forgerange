"use client";

// /scoreboard/<key>: the defense event scoreboard with no login, for a
// projector or a touch board. The white cell makes the link (and can take it
// away) on the event's Defense scoring page. Team names, scores and up/down
// only: no reasons, no addresses.

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import type { Board } from "@/lib/api/defense";
import { Scoreboard } from "@/components/defense/Scoreboard";

const EVERY_MS = 10_000;

export default function PublicScoreboardPage() {
  const { key } = useParams<{ key: string }>();
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stop = false;
    async function load() {
      try {
        const answer = await api.getPublicBoard(key);
        if (!stop) {
          setBoard(answer);
          setError(null);
        }
      } catch (err) {
        if (!stop) setError(err instanceof Error ? err.message : "No such scoreboard");
      }
    }
    void load();
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [key]);

  return (
    <main className="h-dvh w-full overflow-hidden bg-comp-base text-comp-text p-[2vw]">
      {board ? (
        <Scoreboard board={board} fill />
      ) : (
        <p className="text-2xl text-comp-text-dim">{error ?? "Loading the scoreboard…"}</p>
      )}
    </main>
  );
}
