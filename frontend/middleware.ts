// frontend/middleware.ts
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Protect /admin, /events, /targets, and /sensors routes
  if (
    pathname.startsWith("/admin") ||
    pathname.startsWith("/events") ||
    pathname.startsWith("/targets") ||
    pathname.startsWith("/sensors")
  ) {
    // MUST match FastAPI cookie name
    const cookie = request.cookies.get("session");

    if (!cookie) {
      const loginUrl = new URL("/login", request.url);
      return NextResponse.redirect(loginUrl);
    }
  }

  return NextResponse.next();
}

// Apply middleware to /admin/**, /events/**, /targets/**, and /sensors/** routes
export const config = {
  matcher: [
    "/admin/:path*",
    "/events/:path*",
    "/targets/:path*",
    "/sensors/:path*",
  ],
};
