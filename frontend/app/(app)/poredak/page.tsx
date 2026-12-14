import type { Metadata } from "next";
import { ScoreboardPage } from "@/components/results/ScoreboardPage";

export const metadata: Metadata = { title: "Poredak" };

export default function Page() {
  return <ScoreboardPage />;
}
