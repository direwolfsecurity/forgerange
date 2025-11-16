// app/api/admin/targets/route.ts
import { NextRequest, NextResponse } from "next/server";
import { FORGERANGE_API_BASE } from "@/lib/backend";

const BACKEND_URL = `${FORGERANGE_API_BASE}/api/v1/entities/targets`;

export async function GET(_req: NextRequest) {
  const res = await fetch(BACKEND_URL, {
    method: "GET",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

