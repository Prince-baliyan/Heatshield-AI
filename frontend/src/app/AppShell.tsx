import { useEffect, useRef, useState, type ReactNode } from "react";
import { useAuth } from "../auth/AuthContext";
import { Badge } from "../components/ui";
import { formatRole, ProfileAvatar } from "./ProfileIdentity";

const navigation = [
  { label: "Overview", path: "/app", icon: "dashboard" },
  { label: "New assessment", path: "/app/assessments/new", icon: "add" },
  { label: "Assessments", path: "/app/assessments", icon: "assignment" },
  { label: "Locations", path: "/app/locations", icon: "location" },
  { label: "Compare areas", path: "/app/compare", icon: "compare" },
  { label: "Recommendations", path: "/app/recommendations", icon: "recommendations" },
  { label: "Profile", path: "/app/profile", icon: "profile" },
];

const dataNavigation = [
  { label: "Data Sources", path: "/app/data-sources", icon: "sources" },
  { label: "Datasets", path: "/app/datasets", icon: "datasets" },
  { label: "Indicator Observations", path: "/app/observations", icon: "observations" },
];

const desktopNavigation = navigation.filter((item) =>
  ["/app", "/app/assessments/new", "/app/assessments", "/app/locations"].includes(item.path),
);

const pageTitles: Record<string, string> = {
  "/app": "Overview",
  "/app/forecast-risk": "Forecast risk",
  "/app/assessments/new": "New assessment",
  "/app/assessments": "Assessment history",
  "/app/recommendations": "Applied recommendations",
  "/app/locations": "Locations",
  "/app/compare": "Area comparison",
  "/app/data-sources": "Data sources",
  "/app/datasets": "Datasets",
  "/app/observations": "Indicator observations",
  "/app/profile": "Profile",
};

function isActive(path: string, itemPath: string) {
  if (itemPath === "/app") return path === itemPath;
  if (itemPath === "/app/assessments") {
    return path === itemPath ||
      (path.startsWith(`${itemPath}/`) && path !== "/app/assessments/new");
  }
  return path === itemPath;
}

export function AppShell({
  path,
  children,
}: {
  path: string;
  children: ReactNode;
}) {
  const { state, logout } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [isMobileLayout, setIsMobileLayout] = useState(
    () => typeof window !== "undefined" && window.matchMedia("(max-width: 1279px)").matches,
  );
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [moreMenuOpen, setMoreMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const accountMenuRef = useRef<HTMLDivElement>(null);
  const accountTriggerRef = useRef<HTMLButtonElement>(null);
  const moreMenuRef = useRef<HTMLDivElement>(null);
  const moreTriggerRef = useRef<HTMLButtonElement>(null);
  const sidebarRef = useRef<HTMLElement>(null);
  const navigationTriggerRef = useRef<HTMLButtonElement>(null);
  const user = state.status === "ready" ? state.user : null;
  const isAdmin = user !== null && ["staff", "superuser"].includes(user.role);
  const title =
    path.startsWith("/app/assessments/") &&
    path !== "/app/assessments/new"
      ? "Assessment details"
      : pageTitles[path] ?? "HeatShield application";
  const isAssessmentCreate = path === "/app/assessments/new";

  useEffect(() => {
    const mobileQuery = window.matchMedia("(max-width: 1279px)");
    const updateLayout = () => setIsMobileLayout(mobileQuery.matches);
    updateLayout();
    mobileQuery.addEventListener("change", updateLayout);
    return () => mobileQuery.removeEventListener("change", updateLayout);
  }, []);

  useEffect(() => {
    if (!accountMenuOpen && !moreMenuOpen) return;

    function handlePointerDown(event: PointerEvent) {
      if (!(event.target instanceof Node)) return;
      if (!accountMenuRef.current?.contains(event.target)) setAccountMenuOpen(false);
      if (!moreMenuRef.current?.contains(event.target)) setMoreMenuOpen(false);
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      if (accountMenuOpen) {
        setAccountMenuOpen(false);
        accountTriggerRef.current?.focus();
      }
      if (moreMenuOpen) {
        setMoreMenuOpen(false);
        moreTriggerRef.current?.focus();
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [accountMenuOpen, moreMenuOpen]);

  useEffect(() => {
    if (!isMobileLayout || !sidebarOpen) return;
    const sidebar = sidebarRef.current;
    const focusableElements = () =>
      Array.from(
        sidebar?.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ) ?? [],
      );
    focusableElements()[0]?.focus();

    function handleNavigationKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setSidebarOpen(false);
        navigationTriggerRef.current?.focus();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = focusableElements();
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (!first || !last) {
        event.preventDefault();
        return;
      }
      if (!sidebar?.contains(document.activeElement)) {
        event.preventDefault();
        first.focus();
      } else if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", handleNavigationKeyDown);
    return () => document.removeEventListener("keydown", handleNavigationKeyDown);
  }, [isMobileLayout, sidebarOpen]);

  function closeSidebar() {
    setSidebarOpen(false);
    navigationTriggerRef.current?.focus();
  }

  async function signOut() {
    setLogoutError(null);
    setSigningOut(true);
    try {
      await logout();
      setAccountMenuOpen(false);
      setSidebarOpen(false);
      window.location.replace("/");
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : "Could not sign out.");
    } finally {
      setSigningOut(false);
    }
  }

  function navigationLink(item: (typeof navigation)[number], mobile = false) {
    const active = isActive(path, item.path);
    return (
      <a
        key={item.path}
        href={item.path}
        onClick={() => {
          setSidebarOpen(false);
          setMoreMenuOpen(false);
        }}
        aria-current={active ? "page" : undefined}
        className={`hs-nav-link ${active ? "hs-nav-link-active" : ""} ${mobile ? "hs-mobile-nav-link" : ""}`}
      >
        <NavIcon name={item.icon} />
        {item.label}
      </a>
    );
  }

  return (
    <div className={`min-h-screen bg-main-bg text-primary-text ${isAssessmentCreate ? "hs-assessment-shell" : ""}`}>
      <a href="#main-content" className="hs-skip-link">Skip to content</a>

      {isMobileLayout && sidebarOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 z-40 bg-primary-text/20 xl:hidden"
          onClick={closeSidebar}
        />
      )}

      <header className="hs-app-header sticky top-0 z-30 border-b border-border-subtle bg-card-bg">
        <div className="hs-page flex min-h-[72px] items-center justify-between gap-4 py-3">
          <a href="/app" className="hs-brand shrink-0" aria-label="HeatShield-AI dashboard">
            <span className="hs-brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5">
                <path d="M12 3v10.2a4.3 4.3 0 1 0 3 4.1V3a3 3 0 0 0-6 0v9.2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                <path d="M12 17V7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </span>
            <span className="font-display text-base font-bold text-primary-text sm:text-lg">HeatShield-AI</span>
          </a>

          <nav aria-label="Application navigation" className="hidden items-center gap-1 xl:flex">
            {desktopNavigation.map((item) => navigationLink(item))}
            <div className="relative" ref={moreMenuRef}>
              <button
                ref={moreTriggerRef}
                type="button"
                aria-expanded={moreMenuOpen}
                aria-controls="app-more-menu"
                onClick={() => setMoreMenuOpen((open) => !open)}
                className={`hs-nav-link ${moreMenuOpen || [...navigation, ...dataNavigation].some((item) => isActive(path, item.path) && !desktopNavigation.some((primary) => primary.path === item.path)) ? "hs-nav-link-active" : ""}`}
              >
                More
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" className={`h-4 w-4 transition-transform ${moreMenuOpen ? "rotate-180" : ""}`}>
                  <path d="m5 7.5 5 5 5-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
              {moreMenuOpen && (
                <div id="app-more-menu" className="hs-popover hs-more-menu absolute right-0 top-[calc(100%+0.75rem)] z-50 rounded-xl border border-border-subtle bg-card-bg p-2 shadow-lg">
                  <p className="hs-menu-label px-3 py-2 text-xs font-semibold text-muted-text">Workspace</p>
                  {navigation
                    .filter((item) => !desktopNavigation.some((primary) => primary.path === item.path))
                    .map((item) => navigationLink(item))}
                  <p className="hs-menu-label mt-2 border-t border-border-subtle px-3 py-2 text-xs font-semibold text-muted-text">
                    {isAdmin ? "Data management" : "Data catalog"}
                  </p>
                  {dataNavigation.map((item) => navigationLink(item))}
                </div>
              )}
            </div>
          </nav>

          <div className="flex items-center gap-2">
            <div ref={accountMenuRef} className="relative">
              <button
                ref={accountTriggerRef}
                type="button"
                aria-label={`Account menu for ${user?.username ?? "user"}`}
                aria-expanded={accountMenuOpen}
                aria-controls="account-menu"
                onClick={() => {
                  setLogoutError(null);
                  setAccountMenuOpen((open) => !open);
                  setMoreMenuOpen(false);
                }}
                className="hs-account-trigger"
              >
                {user && <ProfileAvatar user={user} />}
                <span className="hidden max-w-36 truncate text-sm font-medium text-primary-text sm:block">
                  {user?.username ?? "Account"}
                </span>
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" className={`hidden h-4 w-4 text-secondary-text transition-transform sm:block ${accountMenuOpen ? "rotate-180" : ""}`}>
                  <path d="m5 7.5 5 5 5-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
              {accountMenuOpen && (
                <div id="account-menu" className="hs-popover absolute right-0 top-[calc(100%+0.75rem)] z-50 w-[min(20rem,calc(100vw-1.5rem))] overflow-hidden rounded-xl border border-border-subtle bg-card-bg shadow-lg">
                  <div className="flex items-center gap-3 border-b border-border-subtle p-4">
                    {user && <ProfileAvatar user={user} />}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-primary-text">{user?.username ?? "Signed in"}</p>
                      <p className="truncate text-xs text-secondary-text">{user?.email || "Email not provided"}</p>
                      {user && <Badge variant="cyan" className="mt-2">{formatRole(user.role)}</Badge>}
                    </div>
                  </div>
                  <nav aria-label="Account navigation" className="p-2">
                    <a
                      href="/app/profile"
                      aria-current={path === "/app/profile" ? "page" : undefined}
                      onClick={() => setAccountMenuOpen(false)}
                      className="hs-popover-link"
                    >
                      <NavIcon name="profile" />
                      My Profile
                    </a>
                    <a href="/app" onClick={() => setAccountMenuOpen(false)} className="hs-popover-link">
                      <NavIcon name="dashboard" />
                      Dashboard
                    </a>
                  </nav>
                  <div className="border-t border-border-subtle p-2">
                    <button
                      type="button"
                      disabled={signingOut}
                      onClick={() => void signOut()}
                      className="hs-popover-link w-full text-left text-danger-text hover:bg-danger-bg"
                    >
                      <NavIcon name="signout" />
                      {signingOut ? "Signing out…" : "Sign out"}
                    </button>
                    {logoutError && <p role="alert" className="px-3 pb-2 text-xs leading-5 text-danger-text">{logoutError}</p>}
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              ref={navigationTriggerRef}
              className="hs-mobile-nav-trigger xl:hidden"
              aria-label="Open navigation"
              aria-expanded={sidebarOpen}
              aria-controls="mobile-app-navigation"
            >
              <span aria-hidden="true">☰</span>
            </button>
          </div>
        </div>
      </header>

      <aside
        id="mobile-app-navigation"
        ref={sidebarRef}
        aria-label="Mobile application navigation"
        aria-hidden={isMobileLayout && !sidebarOpen}
        inert={isMobileLayout && !sidebarOpen}
        className={`hs-mobile-drawer fixed inset-x-0 top-[72px] z-50 max-h-[calc(100dvh-72px)] overflow-y-auto border-b border-border-subtle bg-card-bg px-4 py-4 shadow-lg transition-transform xl:hidden ${sidebarOpen ? "translate-y-0" : "-translate-y-[150%]"}`}
      >
        <nav className="hs-mobile-nav-list" aria-label="Workspace navigation">
          {navigation.map((item) => navigationLink(item, true))}
        </nav>
        <div className="mt-4 border-t border-border-subtle pt-3">
          <p className="px-3 pb-2 text-xs font-semibold text-muted-text">{isAdmin ? "Data management" : "Data catalog"}</p>
          <nav className="hs-mobile-nav-list" aria-label="Data navigation">
            {dataNavigation.map((item) => navigationLink(item, true))}
          </nav>
        </div>
        <div className="mt-4 flex items-center justify-between border-t border-border-subtle pt-4">
          <span className="min-w-0 truncate px-3 text-sm text-secondary-text">
            {user?.username ?? "Signed in"}
          </span>
          <button type="button" disabled={signingOut} onClick={() => void signOut()} className="rounded-full px-4 py-2 text-sm font-semibold text-danger-text hover:bg-danger-bg">
            {signingOut ? "Signing out…" : "Sign out"}
          </button>
        </div>
        {logoutError && <p role="alert" className="mt-2 px-3 text-xs leading-5 text-danger-text">{logoutError}</p>}
      </aside>

      <main
        id="main-content"
        className={`hs-app-content mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8 ${isAssessmentCreate ? "hs-assessment-content" : ""}`}
      >
        <div className="mb-5 text-xs text-muted-text">
          Application <span className="px-1">/</span> <span className="text-secondary-text">{title}</span>
        </div>
        {children}
      </main>
    </div>
  );
}

function NavIcon({ name }: { name: string }) {
  const paths: Record<string, ReactNode> = {
    dashboard: <><rect x="3.5" y="3.5" width="7" height="7" rx="1" /><rect x="13.5" y="3.5" width="7" height="7" rx="1" /><rect x="3.5" y="13.5" width="7" height="7" rx="1" /><rect x="13.5" y="13.5" width="7" height="7" rx="1" /></>,
    add: <><path d="M12 5v14M5 12h14" /></>,
    assignment: <><path d="M8 4h8l2 2v14H6V4h2Z" /><path d="M9 10h6M9 14h6" /></>,
    location: <><path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" /><circle cx="12" cy="10" r="2" /></>,
    compare: <><path d="M7 7h12M7 7l3-3M7 7l3 3M17 17H5m12 0-3-3m3 3-3 3" /></>,
    recommendations: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z" /><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z" /></>,
    profile: <><circle cx="12" cy="8" r="3" /><path d="M5.5 20a6.5 6.5 0 0 1 13 0" /></>,
    sources: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></>,
    datasets: <><path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" /></>,
    observations: <><path d="M3 12h3l3-7 5 14 3-7h4" /></>,
    signout: <><path d="M10 5H5v14h5" /><path d="m14 8 4 4-4 4m4-4H9" /></>,
  };
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px] shrink-0">
      <g stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</g>
    </svg>
  );
}
