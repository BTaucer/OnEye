"use client";
import { useEffect } from "react";
import { api } from "@/lib/api";

/** Fires `app_open` once per browser session. Failures are ignored. */
export function AppOpenTracker() {
  useEffect(() => {
    try {
      if (sessionStorage.getItem("oneye.app_open")) return;
      sessionStorage.setItem("oneye.app_open", "1");
    } catch {
      /* storage unavailable: still fire */
    }
    api.trackEvent("app_open").catch(() => {});
  }, []);
  return null;
}
