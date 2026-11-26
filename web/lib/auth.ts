import "server-only"

import { headers } from "next/headers"

/**
 * Pluggable console auth (PLAN.md "Database portability"):
 *   AUTH_MODE=none  (default) no login — for a local console on 127.0.0.1
 *   AUTH_MODE=basic HTTP Basic auth with BASIC_AUTH_USER / BASIC_AUTH_PASSWORD (proxy.ts)
 * proxy.ts sets ACTOR_HEADER to the signed-in user on every request it lets through (and strips
 * any value the client sent), so server code can attribute changes.
 */

export type AuthMode = "none" | "basic"

export const ACTOR_HEADER = "x-bizhack-user"

export function authMode(): AuthMode {
  return process.env.AUTH_MODE?.trim().toLowerCase() === "basic" ? "basic" : "none"
}

/** Who is acting (command.created_by, manual_task payload): the basic-auth user, else "console". */
export async function currentActor(): Promise<string> {
  try {
    const user = (await headers()).get(ACTOR_HEADER)?.trim()
    return user ? `console:${user.slice(0, 60)}` : "console"
  } catch {
    // Outside a request (scripts, build): no user.
    return "console"
  }
}
