import type { AuthUser } from "../services/api";

export function getUserInitials(user: Pick<AuthUser, "username" | "email">) {
  const identity = user.username.trim() || user.email.trim();
  const parts = identity.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  if (parts.length > 1) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return identity.slice(0, 2).toUpperCase();
}

export function formatRole(role: string) {
  return role
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function ProfileAvatar({
  user,
  size = "md",
}: {
  user: Pick<AuthUser, "username" | "email">;
  size?: "md" | "lg";
}) {
  const large = size === "lg";
  return (
    <span
      aria-hidden="true"
      className={`hs-profile-avatar grid shrink-0 place-items-center rounded-full border font-semibold tracking-wide ${
        large ? "h-24 w-24 text-2xl" : "h-10 w-10 text-sm"
      }`}
    >
      {getUserInitials(user)}
    </span>
  );
}
