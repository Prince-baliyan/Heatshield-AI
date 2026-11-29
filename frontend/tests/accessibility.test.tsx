import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { AuthPage } from "../src/auth/AuthPage.tsx";
import { AuthProvider } from "../src/auth/AuthContext.tsx";
import { EditorModal } from "../src/app/AdminDataManagement.tsx";
import { AppShell } from "../src/app/AppShell.tsx";
import { ProfileAvatar } from "../src/app/ProfileIdentity.tsx";
import { ErrorPanel, LoadingPanel, PageHeading, Table } from "../src/app/AppUI.tsx";
import { Badge, Button, StatusIndicator } from "../src/components/ui/index.ts";
import { PlatformShell } from "../src/components/layout/PlatformShell.tsx";

function luminance(hex: string): number {
  const channels = hex.match(/[0-9a-f]{2}/gi)?.map((channel) => Number.parseInt(channel, 16) / 255);
  assert.ok(channels && channels.length === 3, `Expected a six-digit hex color: ${hex}`);
  const linear = channels.map((channel) =>
    channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4,
  );
  return linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
}

function contrastRatio(foreground: string, background: string): number {
  const first = luminance(foreground);
  const second = luminance(background);
  return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
}

test("shared muted text, input borders, and focus colors meet contrast thresholds", () => {
  const css = readFileSync("src/styles.css", "utf8");
  assert.ok(css.includes(".text-slate-500,\n.text-slate-600 {\n  color: #5a6577;"));
  assert.ok(css.includes('input:not([type="checkbox"]):not([type="radio"]),\nselect,\ntextarea {\n  border-color: #7b8495;'));
  assert.ok(css.includes(":focus-visible {\n  outline: 2px solid #095fbd"));
  assert.ok(css.includes(".hs-skip-link:focus {\n  transform: translateY(0);"));

  assert.ok(contrastRatio("#5a6577", "#ffffff") >= 4.5);
  assert.ok(contrastRatio("#7b8495", "#ffffff") >= 3);
  assert.ok(contrastRatio("#095fbd", "#ffffff") >= 3);
});

test("primary button gradient preserves readable white text at every stop", () => {
  const html = renderToStaticMarkup(<Button>Save changes</Button>);
  assert.match(html, /from-primary to-primary-grad-end/);
  for (const background of ["#095fbd", "#1570d1"]) {
    assert.ok(
      contrastRatio("#ffffff", background) >= 4.5,
      `White button text contrast failed on ${background}`,
    );
  }
});

test("login and registration controls have programmatically associated labels", () => {
  const html = renderToStaticMarkup(
    <AuthProvider>
      <AuthPage mode="register" />
    </AuthProvider>,
  );
  for (const label of ["Username", "Email", "Password", "Confirm password"]) {
    assert.match(html, new RegExp(`<label[^>]*>${label}[\\s\\S]*?<input`));
  }
  assert.match(html, /type="email"/);
  assert.match(html, /type="password"/);
  assert.match(html, /class="hs-auth-shell"/);
  assert.match(html, /id="auth-form"/);
  assert.doesNotMatch(html, /hs-public-header|<footer/);
});

test("profile avatar uses visible initials on a light-blue surface", () => {
  const html = renderToStaticMarkup(
    <ProfileAvatar user={{ username: "Jane Doe", email: "jane@example.invalid" }} />,
  );
  assert.match(html, /class="hs-profile-avatar/);
  assert.match(html, /JD/);
});

test("More navigation styles stack links with touch-sized spacing", () => {
  const css = readFileSync("src/styles.css", "utf8");
  assert.match(css, /\.hs-more-menu \.hs-nav-link \{\s*display: flex;\s*width: 100%;/);
  assert.match(css, /min-height: 2\.75rem;/);
});

test("public and application shells provide skip links and one page-level heading", () => {
  const publicHtml = renderToStaticMarkup(
    <AuthProvider>
      <PlatformShell><h1>Welcome</h1></PlatformShell>
    </AuthProvider>,
  );
  assert.match(publicHtml, /href="#main-content"[^>]*>Skip to content/);
  assert.match(publicHtml, /<main id="main-content"><h1>Welcome<\/h1><\/main>/);

  const appHtml = renderToStaticMarkup(
    <AuthProvider>
      <AppShell path="/app"><PageHeading title="Overview" /></AppShell>
    </AuthProvider>,
  );
  assert.match(appHtml, /href="#main-content"[^>]*>Skip to content/);
  assert.match(appHtml, /<main id="main-content"/);
  assert.equal((appHtml.match(/<h1(?:\s|>)/g) ?? []).length, 1);
});

test("assessment create route preserves natural document vertical scrolling and sticky header", () => {
  const html = renderToStaticMarkup(
    <AuthProvider>
      <AppShell path="/app/assessments/new"><PageHeading title="Create assessment" /></AppShell>
    </AuthProvider>,
  );
  const css = readFileSync("src/styles.css", "utf8");

  assert.match(html, /class="min-h-screen bg-main-bg text-primary-text hs-assessment-shell"/);
  assert.match(html, /class="hs-app-content[^"]*hs-assessment-content"/);
  assert.match(html, /class="hs-app-header sticky top-0/);
  assert.doesNotMatch(css, /body:has\(\.hs-assessment-shell\)\s*\{[^}]*(height:\s*100dvh|overflow:\s*hidden)/);
  assert.match(css, /\.hs-assessment-shell,\s*\.hs-assessment-content,\s*\.assessment-form-panel,\s*\.assessment-result-panel\s*\{\s*overflow:\s*visible;/);
});

test("dialogs have an accessible name and labelled close control", () => {
  const html = renderToStaticMarkup(
    <EditorModal
      title="Edit source"
      saving={false}
      error={null}
      onClose={() => {}}
      onSubmit={(event) => event.preventDefault()}
    >
      <label>Source name<input /></label>
    </EditorModal>,
  );
  assert.match(html, /role="dialog"/);
  assert.match(html, /aria-modal="true"/);
  assert.match(html, /aria-labelledby="admin-editor-title"/);
  assert.match(html, /id="admin-editor-title"[^>]*>Edit source/);
  assert.match(html, /aria-label="Close form"/);
});

test("tables expose a keyboard-scrollable region and scoped headers", () => {
  const html = renderToStaticMarkup(
    <Table headers={["Area", "Readiness"]}>
      <tr><td>Central</td><td>READY</td></tr>
    </Table>,
  );
  assert.match(html, /role="region" aria-label="Scrollable data table" tabindex="0"/);
  assert.equal((html.match(/scope="col"/g) ?? []).length, 2);
});

test("status and risk variants retain visible text labels instead of color-only meaning", () => {
  const html = renderToStaticMarkup(
    <>
      <Badge variant="green">READY</Badge>
      <Badge variant="orange">NOT READY</Badge>
      <Badge variant="red">HIGH PRIORITY</Badge>
      <StatusIndicator tone="danger" label="Unavailable" />
      <Button aria-label="Open navigation">Open</Button>
    </>,
  );
  for (const label of ["READY", "NOT READY", "HIGH PRIORITY", "Unavailable", "Open navigation"]) {
    assert.ok(html.includes(label));
  }
});

test("loading and error states are announced to assistive technology", () => {
  const html = renderToStaticMarkup(
    <>
      <LoadingPanel label="Loading assessments" />
      <ErrorPanel error={new Error("Unable to load assessments")} />
    </>,
  );
  assert.match(html, /role="status" aria-live="polite"/);
  assert.match(html, /class="sr-only">Loading assessments<\/span>/);
  assert.match(html, /role="alert"[^>]*>Unable to load assessments/);
});
