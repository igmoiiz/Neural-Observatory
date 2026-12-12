import { NextResponse, type NextRequest } from "next/server";

// Runs before every request, including the /api/v1 rewrite. The rewrite replaces
// the Host header, so the API's own allowlist cannot see a DNS-rebinding domain;
// refuse it here instead (Security.md §13).
const ALLOWED_HOSTNAMES = new Set(["127.0.0.1", "localhost"]);

export function proxy(request: NextRequest): NextResponse {
  const host = (request.headers.get("host") ?? "").toLowerCase().replace(/:\d+$/, "");
  if (!ALLOWED_HOSTNAMES.has(host)) {
    return new NextResponse("Invalid Host header\n", { status: 400 });
  }
  return NextResponse.next();
}
