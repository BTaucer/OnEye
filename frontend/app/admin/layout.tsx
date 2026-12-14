import { Suspense } from "react";
import { AuthGuard } from "@/components/shared/AuthGuard";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { Navbar } from "@/components/shared/Navbar";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<LoadingScreen />}>
      <AuthGuard>
      <Navbar />
      <main className="w-full flex-1 px-4 pt-4 pb-24">{children}</main>
    </AuthGuard>
    </Suspense>
  );
}
