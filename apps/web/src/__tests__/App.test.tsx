import { render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import App from "../App"

function makeResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("App readiness page", () => {
  it("shows the loading state first", () => {
    const never = new Promise<Response>(() => {})
    vi.stubGlobal("fetch", vi.fn(() => never))
    render(<App apiUrl="http://localhost:8000" />)
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("VeriCourt")
    expect(screen.getByText("Checking health...")).toBeInTheDocument()
  })

  it("shows ready when GET /health/ready returns 200", async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        makeResponse(200, {
          status: "ready",
          checks: { postgres: "ok", redis: "ok" },
        })
      )
    )
    vi.stubGlobal("fetch", fetchMock)

    render(<App apiUrl="http://localhost:8000" />)
    expect(await screen.findByRole("heading", { name: "Ready" })).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/health/ready",
      expect.objectContaining({ method: "GET" })
    )
  })

  it("shows unavailable with failed checks when /health/ready returns 503", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          makeResponse(503, {
            status: "not_ready",
            checks: { postgres: "failed", redis: "timeout" },
          })
        )
      )
    )

    render(<App apiUrl="http://localhost:8000" />)
    expect(await screen.findByRole("heading", { name: "Unavailable" })).toBeInTheDocument()
    expect(screen.getByText("postgres: failed")).toBeInTheDocument()
    expect(screen.getByText("redis: timeout")).toBeInTheDocument()
  })

  it("shows error on network failure", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("connection refused"))))

    render(<App apiUrl="http://localhost:8000" />)
    expect(await screen.findByRole("heading", { name: "Error" })).toBeInTheDocument()
    expect(screen.getByText("Network error: connection refused")).toBeInTheDocument()
  })

  it("shows error on unexpected HTTP status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(makeResponse(500, { error: "boom" })))
    )

    render(<App apiUrl="http://localhost:8000" />)
    expect(await screen.findByRole("heading", { name: "Error" })).toBeInTheDocument()
    expect(screen.getByText("Unexpected response from API (HTTP 500)")).toBeInTheDocument()
  })

  it("aborts the in-flight request on unmount", () => {
    let receivedSignal: AbortSignal | undefined
    const never = new Promise<Response>(() => {})
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
        receivedSignal = init?.signal ?? undefined
        return never
      })
    )

    const { unmount } = render(<App apiUrl="http://localhost:8000" />)
    expect(receivedSignal?.aborted).toBe(false)
    unmount()
    expect(receivedSignal?.aborted).toBe(true)
  })

  it("does not update state after unmount", async () => {
    let resolveResponse: ((value: Response) => void) | undefined
    const pending = new Promise<Response>((resolve) => {
      resolveResponse = resolve
    })
    vi.stubGlobal("fetch", vi.fn(() => pending))

    const { unmount } = render(<App apiUrl="http://localhost:8000" />)
    unmount()
    resolveResponse?.(
      makeResponse(200, { status: "ready", checks: { postgres: "ok", redis: "ok" } })
    )
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "Ready" })).not.toBeInTheDocument()
    })
  })
})
