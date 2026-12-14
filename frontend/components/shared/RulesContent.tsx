"use client";
import { useEffect } from "react";
import { api } from "@/lib/api";
import { useMe } from "@/lib/auth";

/** Fires analytics `rules_view` when a signed-in user opens the rules page. */
export function RulesViewTracker() {
  const { me } = useMe();
  const signedIn = !!me;
  useEffect(() => {
    if (signedIn) api.trackEvent("rules_view").catch(() => {});
  }, [signedIn]);
  return null;
}
