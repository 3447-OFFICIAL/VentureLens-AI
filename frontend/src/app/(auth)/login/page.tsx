import { AuthForm } from "@/components/auth-form";

export const metadata = { title: "Sign in · VentureLens AI" };

export default function Login() {
  return <AuthForm mode="login" />;
}
