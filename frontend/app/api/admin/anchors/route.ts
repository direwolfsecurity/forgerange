// app/api/admin/anchors/route.ts
import { NextRequest, NextResponse } from "next/server";
import { FORGERANGE_API_BASE } from "@/lib/backend";

const BACKEND_URL = `${FORGERANGE_API_BASE}/api/v1/entities/anchors`;

export async function GET(_req: NextRequest) {
  const res = await fetch(BACKEND_URL, {
    method: "GET",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

export async function POST(req: NextRequest) {
  const body = await req.json();

  const res = await fetch(BACKEND_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

