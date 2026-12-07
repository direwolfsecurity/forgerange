import { LoginCard } from "@/components/auth/LoginCard";

// /start: the page a teacher writes on the board for a player's first
// login (alias + one-time setup code). Same login, worded for players.
export default function StartPage() {
  return <LoginCard mode="setup" />;
}
