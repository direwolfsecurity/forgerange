import { NextRequest, NextResponse } from "next/server";
import { FORGERANGE_API_BASE } from "@/lib/backend";

const BACKEND = `${FORGERANGE_API_BASE}/api/v1/entities/users`;

export async function GET() {
  const res = await fetch(BACKEND, { cache: "no-store" });
  return NextResponse.json(await res.json(), { status: res.status });
}

export async function POST(req: NextRequest) {
  const body = await req.json();
  const res = await fetch(BACKEND, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return NextResponse.json(await res.json(), { status: res.status });
}

