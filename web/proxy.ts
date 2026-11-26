import { timingSafeEqual } from "node:crypto"

import { NextResponse, type NextRequest } from "next/server"

/**
 * Console auth gate (Next 16 `proxy` convention, Node.js runtime). AUTH_MODE:
 *   none  (default) everything is open — bind the server to localhost or a private network.
 *   basic HTTP Basic auth against BASIC_AUTH_USER / BASIC_AUTH_PASSWORD. Missing credentials in
 *         basic mode fail closed (503) instead of silently opening the console.
 * The signed-in user is forwarded to the app in the x-bizhack-user request header (stripped from
 * client requests first, so it can't be spoofed).
 */

const ACTOR_HEADER = "x-bizhack-user"
const REALM = "BizHack console"

function safeEqual(a: string, b: string): boolean {
  const x = Buffer.from(a, "utf8")
  const y = Buffer.from(b, "utf8")
  // Compare equal-length buffers so the timing doesn't leak the length either.
  const len = Math.max(x.length, y.length, 1)
  const xp = Buffer.alloc(len)
  const yp = Buffer.alloc(len)
  x.copy(xp)
  y.copy(yp)
  return timingSafeEqual(xp, yp) && x.length === y.length
}

function parseBasic(header: string | null): { user: string; password: string } | null {
  if (!header?.toLowerCase().startsWith("basic ")) return null
  let decoded: string
  try {
    decoded = Buffer.from(header.slice(6).trim(), "base64").toString("utf8")
  } catch {
    return null
  }
  const i = decoded.indexOf(":")
  if (i < 0) return null
  return { user: decoded.slice(0, i), password: decoded.slice(i + 1) }
}

function forward(request: NextRequest, user: string | null): NextResponse {
  const requestHeaders = new Headers(request.headers)
  requestHeaders.delete(ACTOR_HEADER)
  if (user) requestHeaders.set(ACTOR_HEADER, user)
  return NextResponse.next({ request: { headers: requestHeaders } })
}

export function proxy(request: NextRequest) {
  const mode = process.env.AUTH_MODE?.trim().toLowerCase() || "none"
  if (mode !== "basic") return forward(request, null)

  const expectedUser = process.env.BASIC_AUTH_USER ?? ""
  const expectedPassword = process.env.BASIC_AUTH_PASSWORD ?? ""
  if (!expectedUser || !expectedPassword) {
    return new NextResponse("AUTH_MODE=basic needs BASIC_AUTH_USER and BASIC_AUTH_PASSWORD.", {
      status: 503,
      headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
    })
  }

  const creds = parseBasic(request.headers.get("authorization"))
  // Evaluate both comparisons (no short-circuit) so a wrong user name costs the same time.
  const userOk = creds ? safeEqual(creds.user, expectedUser) : false
  const passOk = creds ? safeEqual(creds.password, expectedPassword) : false
  if (creds && userOk && passOk) return forward(request, creds.user)

  return new NextResponse("Authentication required.", {
    status: 401,
    headers: {
      "www-authenticate": `Basic realm="${REALM}", charset="UTF-8"`,
      "content-type": "text/plain; charset=utf-8",
      "cache-control": "no-store",
    },
  })
}

export const config = {
  // Everything except build assets; the favicon and robots stay public.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|robots.txt).*)"],
}
