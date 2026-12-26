import { AuthForm } from "@/components/auth-form";

export const metadata = { title: "Sign in · VentureLens AI" };

const SSO_ERRORS: Record<string, string> = {
  unavailable: "The sign-on provider could not be reached. Try again.",
  expired: "That sign-on attempt expired. Try again.",
  refused: "The provider did not confirm your identity.",
  unknown: "No VentureLens account uses that address. Ask your firm’s admin to invite you.",
};

export default async function Login({ searchParams }: { searchParams: Promise<{ sso?: string }> }) {
  const { sso } = await searchParams;
  return <AuthForm mode="login" notice={sso ? SSO_ERRORS[sso] : undefined} />;
}
