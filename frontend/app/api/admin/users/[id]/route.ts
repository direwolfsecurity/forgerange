import { NextRequest, NextResponse } from "next/server";
import { FORGERANGE_API_BASE } from "@/lib/backend";

export async function PUT(req: NextRequest, { params }: any) {
  const body = await req.json();
  const res = await fetch(
    `${FORGERANGE_API_BASE}/api/v1/entities/users/${params.id}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }
  );
  return NextResponse.json(await res.json(), { status: res.status });
}

export async function DELETE(_req: NextRequest, { params }: any) {
  const res = await fetch(
    `${FORGERANGE_API_BASE}/api/v1/entities/users/${params.id}`,
    {
      method: "DELETE",
    }
  );
  return NextResponse.json(await res.json().catch(() => ({})), {
    status: res.status,
  });
}

