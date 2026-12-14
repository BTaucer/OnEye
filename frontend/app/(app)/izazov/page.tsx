import type { Metadata } from "next";
import { ChallengePage } from "@/components/player/ChallengePage";

export const metadata: Metadata = { title: "Izazov" };

export default function Page() {
  return <ChallengePage />;
}
