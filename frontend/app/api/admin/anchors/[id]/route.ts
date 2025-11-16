// app/api/admin/anchors/[id]/route.ts
import { NextRequest, NextResponse } from "next/server";
import { FORGERANGE_API_BASE } from "@/lib/backend";

export async function GET(
  _req: NextRequest,
  { params }: { params: { id: string } }
) {
  const url = `${FORGERANGE_API_BASE}/api/v1/entities/anchors/${params.id}`;
  const res = await fetch(url, {
    method: "GET",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

export async function PUT(
  req: NextRequest,
  { params }: { params: { id: string } }
) {
  const body = await req.json();
  const url = `${FORGERANGE_API_BASE}/api/v1/entities/anchors/${params.id}`;

  const res = await fetch(url, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  const data = await res.json();
  return NextResponse.json(data, { status: res.status });
}

export async function DELETE(
  _req: NextRequest,
  { params }: { params: { id: string } }
) {
  const url = `${FORGERANGE_API_BASE}/api/v1/entities/anchors/${params.id}`;

  const res = await fetch(url, {
    method: "DELETE",
  });

  const data = await res.json().catch(() => ({}));
  return NextResponse.json(data, { status: res.status });
}

