"use client";

// The defense event scoreboard for signed-in people. Everyone who can see the
// event sees it, unless the white cell hid it. Updates every 10 seconds.

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { api } from "@/lib/api";
import type { Board } from "@/lib/api/defense";
import { Scoreboard } from "@/components/defense/Scoreboard";

const EVERY_MS = 10_000;

export default function EventBoardPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stop = false;
    async function load() {
      try {
        const answer = await api.getBoard(eventId);
        if (!stop) {
          setBoard(answer);
          setError(null);
        }
      } catch (err) {
        if (!stop) setError(err instanceof Error ? err.message : "Could not load the scoreboard");
      }
    }
    void load();
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [eventId]);

  return (
    <div className="p-6 space-y-4">
      <Link href={`/events/${eventId}`} className="text-xs text-comp-text-dim inline-flex items-center gap-1">
        <ArrowLeft className="w-3 h-3" /> Event
      </Link>
      {error && <p className="text-lg text-comp-text-dim">{error}</p>}
      {board && <Scoreboard board={board} />}
    </div>
  );
}
