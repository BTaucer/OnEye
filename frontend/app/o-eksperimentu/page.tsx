import type { Metadata } from "next";
import { InfoPage } from "@/components/shared/InfoPage";
import { ExperimentContent } from "@/components/shared/ExperimentContent";

export const metadata: Metadata = { title: "O eksperimentu" };

export default function ExperimentPage() {
  return (
    <InfoPage title="O eksperimentu i privatnosti">
      <ExperimentContent />
    </InfoPage>
  );
}
