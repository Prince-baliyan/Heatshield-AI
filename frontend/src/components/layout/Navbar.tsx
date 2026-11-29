import { useEffect, useState } from "react";
import { useAuth } from "../../auth/AuthContext";

const navigation = [
  { label: "Overview", href: "/#overview" },
  { label: "Capabilities", href: "/#capabilities" },
  { label: "How It Works", href: "/#how-it-works" },
  { label: "Data & Methodology", href: "/#methodology" },
];

export function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const { state, logout } = useAuth();
  const user = state.status === "ready" ? state.user : null;

  async function handleLogout() {
    setLogoutError(null);
    try {
      await logout();
      window.location.replace("/");
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : "Could not sign out.");
    }
  }

  useEffect(() => {
    const desktopQuery = window.matchMedia("(min-width: 1024px)");

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setMenuOpen(false);
    }

    function closeAtDesktop(event: MediaQueryListEvent) {
      if (event.matches) setMenuOpen(false);
    }

    window.addEventListener("keydown", closeOnEscape);
    desktopQuery.addEventListener("change", closeAtDesktop);
    return () => {
      window.removeEventListener("keydown", closeOnEscape);
      desktopQuery.removeEventListener("change", closeAtDesktop);
    };
  }, []);

  return (
    <header className="hs-public-header sticky top-0 z-50 border-b border-border-subtle bg-card-bg">
      <nav aria-label="Primary navigation" className="hs-page flex min-h-[72px] items-center justify-between gap-4 py-3">
        <a
          href="/#overview"
          className="hs-brand shrink-0"
          onClick={() => setMenuOpen(false)}
          aria-label="HeatShield AI overview"
        >
          <span className="hs-brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5">
              <path d="M12 3v10.2a4.3 4.3 0 1 0 3 4.1V3a3 3 0 0 0-6 0v9.2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
              <path d="M12 17V7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </span>
          <span className="font-display text-base font-bold text-primary-text sm:text-lg">HeatShield-AI</span>
        </a>

        <div className="hidden items-center gap-1 lg:flex">
          {navigation.map((item) => (
            <a key={item.href} href={item.href} className="hs-public-nav-link">
              {item.label}
            </a>
          ))}
        </div>

        <div className="hidden items-center gap-2 lg:flex">
          {user ? (
            <>
              <span className="max-w-36 truncate px-3 text-sm text-secondary-text">{user.username}</span>
              <a href="/app" className="hs-public-nav-link">Open dashboard</a>
              <button type="button" onClick={handleLogout} className="hs-public-nav-link">
                Sign out
              </button>
            </>
          ) : (
            <>
              <a href="/login?next=%2Fapp" className="hs-public-nav-link">Sign in</a>
              <a href="/register" className="hs-primary-link">Get Started</a>
            </>
          )}
        </div>

        <button
          type="button"
          aria-expanded={menuOpen}
          aria-controls="mobile-navigation"
          onClick={() => setMenuOpen((open) => !open)}
          className="hs-mobile-nav-trigger lg:hidden"
        >
          <span className="sr-only">{menuOpen ? "Close menu" : "Open menu"}</span>
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none">
            {menuOpen ? (
              <path d="M6 6l12 12M18 6 6 18" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            ) : (
              <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
            )}
          </svg>
        </button>
      </nav>

      <div id="mobile-navigation" hidden={!menuOpen} className="hs-public-mobile-nav border-t border-border-subtle bg-card-bg px-4 py-4 lg:hidden">
        <div className="mx-auto flex max-w-7xl flex-col gap-1.5">
          {navigation.map((item) => (
            <a key={item.href} href={item.href} onClick={() => setMenuOpen(false)} className="hs-mobile-nav-link">
              {item.label}
            </a>
          ))}
          {user ? (
            <>
              <span className="px-3 py-2 text-sm text-secondary-text">Signed in as {user.username}</span>
              <a href="/app" onClick={() => setMenuOpen(false)} className="hs-mobile-nav-link">Open dashboard</a>
              <button
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  void handleLogout();
                }}
                className="hs-mobile-nav-link text-left"
              >
                Sign out
              </button>
            </>
          ) : (
            <>
              <a href="/login?next=%2Fapp" onClick={() => setMenuOpen(false)} className="hs-mobile-nav-link">Sign in</a>
              <a href="/register" onClick={() => setMenuOpen(false)} className="hs-primary-link mt-2 justify-center">Get Started</a>
            </>
          )}
        </div>
      </div>
      {logoutError && <p role="alert" className="hs-page pb-3 text-right text-sm text-danger-text">{logoutError}</p>}
    </header>
  );
}
