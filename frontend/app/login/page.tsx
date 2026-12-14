import type { Metadata } from "next";
import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "Prijava" };

export default function LoginPage() {
  return <LoginForm />;
}
