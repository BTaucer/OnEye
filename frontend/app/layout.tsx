import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";
import { ServiceWorkerRegister } from "@/components/shared/ServiceWorkerRegister";

export const metadata: Metadata = {
  title: { default: "OnEye", template: "%s · OnEye" },
  description: "OnEye – igra prepoznavanja umjetno generiranih slika na društvenim mrežama.",
  applicationName: "OnEye",
  icons: { icon: "/icon.svg", apple: "/icons/icon-192.png" },
};

export const viewport: Viewport = {
  themeColor: "#0B1F3A",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="hr" className="h-full antialiased">
      <body className="min-h-full">
        {/* Mobile-only app: one phone-width column, centred on larger screens. */}
        <div id="app-column" className="relative mx-auto flex min-h-dvh w-full max-w-[430px] flex-col overflow-x-clip bg-navy">
          <AuthProvider>{children}</AuthProvider>
          <ServiceWorkerRegister />
        </div>
      </body>
    </html>
  );
}
