import type { Metadata } from "next";
import { HomePage } from "@/components/player/HomePage";

export const metadata: Metadata = { title: "Početna" };

export default function Page() {
  return <HomePage />;
}
