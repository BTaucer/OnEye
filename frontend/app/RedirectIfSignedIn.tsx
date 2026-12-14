"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useMe } from "@/lib/auth";

/** Signed-in users go straight to the game (or to consent). */
export function RedirectIfSignedIn() {
  const { me } = useMe();
  const router = useRouter();
  useEffect(() => {
    if (me) router.replace(me.has_consented ? (me.is_staff ? "/admin" : "/pocetna") : "/privola");
  }, [me, router]);
  return null;
}
