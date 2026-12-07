// A player's first login uses the one-time setup code from their teacher.
// The code is typed on /start, then asked for again by the "choose your
// password" form. To save typing it twice, /start keeps it in this tab's
// sessionStorage until the new password is saved (or the tab closes).

const KEY = "forgerange:setup-code";

// Codes are printed as three groups of four lowercase letters/digits
// ("abcd-efgh-jkmn"). Forgive capitals, spaces and missing dashes.
export function normalizeSetupCode(raw: string): string {
  const plain = raw.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (plain.length === 12) {
    return `${plain.slice(0, 4)}-${plain.slice(4, 8)}-${plain.slice(8)}`;
  }
  return raw.trim().toLowerCase();
}

export function rememberSetupCode(code: string): void {
  try {
    sessionStorage.setItem(KEY, code);
  } catch {
    // Private mode or storage off: the player just types it again.
  }
}

export function recallSetupCode(): string {
  try {
    return sessionStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function forgetSetupCode(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // nothing to do
  }
}
