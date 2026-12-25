import { z } from "zod"

const apiUrlSchema = z.string().url()
export type ApiUrl = z.infer<typeof apiUrlSchema>

export interface EnvConfigInput {
  readonly VITE_API_URL?: string | undefined
  readonly DEV?: boolean | undefined
}

export interface AppConfig {
  readonly apiUrl: ApiUrl
}

const DEV_DEFAULT_API_URL = "http://localhost:8000"

export function loadConfig(env: EnvConfigInput): AppConfig {
  const raw = env.VITE_API_URL?.trim()
  if (!raw) {
    if (env.DEV) {
      return { apiUrl: apiUrlSchema.parse(DEV_DEFAULT_API_URL) }
    }
    throw new Error("VITE_API_URL is required in production")
  }
  const parsed = apiUrlSchema.safeParse(raw)
  if (!parsed.success) {
    throw new Error("VITE_API_URL must be a valid URL")
  }
  return { apiUrl: parsed.data }
}

export const config: AppConfig = loadConfig({
  VITE_API_URL: import.meta.env.VITE_API_URL,
  DEV: import.meta.env.DEV,
})
