import { LoginForm } from "@/components/LoginForm";
import { DEMO_LOGINS } from "@/lib/users";

export const metadata = { title: "Sign in - NorthStar Intelligence" };

export default function LoginPage() {
  return <LoginForm demos={DEMO_LOGINS} />;
}
