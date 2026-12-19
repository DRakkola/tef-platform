/**
 * Supabase Client Initialization for the TEF Platform Web Frontend.
 * Provider sessions stay in memory; the backend owns durable HttpOnly sessions.
 */

import { createClient } from "@supabase/supabase-js";
import { config } from "./config";

// Supabase JS requires a nonempty key even when the provider is disabled.
// AuthContext uses the FastAPI-only flow when no publishable key is supplied.
const supabaseAnonKey = config.supabaseAnonKey.trim() || "provider-disabled";

export const supabase = createClient(config.supabaseUrl, supabaseAnonKey, {
  auth: {
    autoRefreshToken: false,
    persistSession: false,
    detectSessionInUrl: true,
    storageKey: "tef_supabase_auth",
  },
});
