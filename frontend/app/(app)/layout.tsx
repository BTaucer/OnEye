import { AuthGuard } from "@/components/shared/AuthGuard";
import { Navbar } from "@/components/shared/Navbar";
import { TodayProvider } from "@/lib/today";
import { AppOpenTracker } from "./AppOpenTracker";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGuard>
      <TodayProvider>
        <AppOpenTracker />
        <Navbar />
        <div className="container-app flex-1 pt-4 pb-24">{children}</div>
      </TodayProvider>
    </AuthGuard>
  );
}
