import { describe, expect, it } from "vitest"

import { loadConfig } from "../config"

describe("loadConfig", () => {
  it("defaults to http://localhost:8000 in dev when VITE_API_URL is unset", () => {
    expect(loadConfig({ DEV: true })).toEqual({
      apiUrl: "http://localhost:8000",
    })
  })

  it("uses the provided VITE_API_URL", () => {
    expect(loadConfig({ DEV: false, VITE_API_URL: "https://api.example.test" })).toEqual({
      apiUrl: "https://api.example.test",
    })
  })

  it("trims whitespace around VITE_API_URL", () => {
    expect(loadConfig({ DEV: false, VITE_API_URL: "  http://localhost:9000  " })).toEqual({
      apiUrl: "http://localhost:9000",
    })
  })

  it("throws in production when VITE_API_URL is missing", () => {
    expect(() => loadConfig({ DEV: false })).toThrow(
      "VITE_API_URL is required in production"
    )
  })

  it("throws when VITE_API_URL is not a valid URL", () => {
    expect(() => loadConfig({ DEV: false, VITE_API_URL: "not-a-url" })).toThrow(
      "VITE_API_URL must be a valid URL"
    )
  })
})
