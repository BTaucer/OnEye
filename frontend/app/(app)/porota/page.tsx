import type { Metadata } from "next";
import { JuryPage } from "@/components/jury/JuryPage";

export const metadata: Metadata = { title: "Porota" };

export default function Page() {
  return <JuryPage />;
}
