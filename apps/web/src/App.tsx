import { useEffect, useState } from "react"
import type { components } from "./api/schema"
import { config } from "./config"

type ReadyBody = components["schemas"]["ReadyResponse"]
type NotReadyBody = components["schemas"]["NotReadyResponse"]
type CheckStatus = "ok" | "failed" | "timeout"

type ViewState =
  | { kind: "loading" }
  | { kind: "ready" }
  | { kind: "unavailable"; checks: Readonly<Record<string, CheckStatus>> }
  | { kind: "error"; message: string }

const CHECK_STATUSES: ReadonlySet<string> = new Set(["ok", "failed", "timeout"])

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function isCheckMap(value: unknown): value is Record<string, CheckStatus> {
  if (!isRecord(value)) {
    return false
  }
  return Object.values(value).every(
    (entry) => typeof entry === "string" && CHECK_STATUSES.has(entry)
  )
}

function isReadyBody(value: unknown): value is ReadyBody {
  return (
    isRecord(value) &&
    value["status"] === "ready" &&
    isCheckMap(value["checks"])
  )
}

function isNotReadyBody(value: unknown): value is NotReadyBody {
  return (
    isRecord(value) &&
    value["status"] === "not_ready" &&
    isCheckMap(value["checks"])
  )
}

export interface AppProps {
  readonly apiUrl?: string | undefined
}

export default function App({ apiUrl = config.apiUrl }: AppProps) {
  const [state, setState] = useState<ViewState>({ kind: "loading" })

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    async function checkReadiness(): Promise<void> {
      try {
        const response = await fetch(new URL("/health/ready", apiUrl).toString(), {
          method: "GET",
          headers: { Accept: "application/json" },
          signal: controller.signal,
        })
        const body: unknown = await response.json().catch(() => null)
        if (!active) {
          return
        }
        if (response.status === 200 && isReadyBody(body)) {
          setState({ kind: "ready" })
          return
        }
        if (response.status === 503 && isNotReadyBody(body)) {
          setState({ kind: "unavailable", checks: body.checks })
          return
        }
        setState({
          kind: "error",
          message: `Unexpected response from API (HTTP ${response.status})`,
        })
      } catch (err: unknown) {
        if (!active) {
          return
        }
        if (err instanceof DOMException && err.name === "AbortError") {
          return
        }
        const message = err instanceof Error ? err.message : "Unknown error"
        setState({ kind: "error", message: `Network error: ${message}` })
      }
    }

    void checkReadiness()
    return () => {
      active = false
      controller.abort()
    }
  }, [apiUrl])

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: "2rem", maxWidth: "720px" }}>
      <h1>VeriCourt — Readiness</h1>

      {state.kind === "loading" && <p>Checking health...</p>}

      {state.kind === "ready" && (
        <section>
          <h2>Ready</h2>
          <p>All readiness checks passed. Postgres and Redis are available.</p>
        </section>
      )}

      {state.kind === "unavailable" && (
        <section>
          <h2>Unavailable</h2>
          <p>One or more readiness checks failed:</p>
          <ul>
            {Object.entries(state.checks).map(([name, status]) => (
              <li key={name}>
                {name}: {status}
              </li>
            ))}
          </ul>
        </section>
      )}

      {state.kind === "error" && (
        <section>
          <h2>Error</h2>
          <p>{state.message}</p>
        </section>
      )}
    </main>
  )
}
