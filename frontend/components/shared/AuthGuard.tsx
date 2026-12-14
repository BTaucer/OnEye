"use client";
import { useRouter, usePathname } from "next/navigation";
import { Suspense, useEffect } from "react";
import { useMe } from "@/lib/auth";
import { LoadingScreen } from "./LoadingScreen";

/**
 * guest -> `/`; signed-in but not consented -> `/privola`; non-staff on `/admin*` -> `/pocetna`.
 * `allowUnconsented` is for /privola itself. Renders children only when access is OK.
 */
function AuthGuardInner({
  children,
  allowUnconsented = false,
}: {
  children: React.ReactNode;
  allowUnconsented?: boolean;
}) {
  const { me, loading } = useMe();
  const router = useRouter();
  const pathname = usePathname();

  let redirect: string | null = null;
  if (!loading) {
    if (!me) redirect = "/";
    else if (!me.has_consented && !allowUnconsented) redirect = "/privola";
    else if (pathname.startsWith("/admin") && !me.is_staff) redirect = "/pocetna";
  }

  useEffect(() => {
    if (redirect) router.replace(redirect);
  }, [redirect, router]);

  if (loading || redirect) return <LoadingScreen />;
  return <>{children}</>;
}

/** Suspense is required by usePathname() under cacheComponents. */
export function AuthGuard(props: { children: React.ReactNode; allowUnconsented?: boolean }) {
  return (
    <Suspense fallback={<LoadingScreen />}>
      <AuthGuardInner {...props} />
    </Suspense>
  );
}
