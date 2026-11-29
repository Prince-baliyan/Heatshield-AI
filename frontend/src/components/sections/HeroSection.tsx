import { Badge, Button, Card } from "../ui";

function HeatIntelligenceVisual() {
  return (
    <Card
      className="relative isolate min-h-[350px] overflow-hidden p-4 sm:min-h-[440px] sm:p-5"
      role="group"
      aria-label="Illustrative urban heat intelligence visualization"
    >
      <Badge variant="orange" className="absolute left-5 top-5 z-10">
        Conceptual illustration · not measured data
      </Badge>

      <div
        aria-hidden="true"
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(circle at 55% 48%, rgba(244,183,64,0.2), transparent 18%), radial-gradient(circle at 50% 52%, rgba(41,152,244,0.1), transparent 44%)",
        }}
      />

      <svg
        aria-hidden="true"
        viewBox="0 0 560 390"
        className="absolute inset-x-2 bottom-16 h-[76%] w-[calc(100%-16px)] sm:bottom-20"
        fill="none"
      >
        <defs>
          <linearGradient id="city-grid" x1="80" y1="320" x2="485" y2="80">
            <stop stopColor="#A8D9FA" />
            <stop offset="0.55" stopColor="#56B8F5" />
            <stop offset="1" stopColor="#2998F4" />
          </linearGradient>
          <radialGradient id="heat-core">
            <stop stopColor="#F4B740" stopOpacity="0.38" />
            <stop offset="0.65" stopColor="#F4B740" stopOpacity="0.12" />
            <stop offset="1" stopColor="#F4B740" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="building-face" x1="0" x2="1" y1="0" y2="1">
            <stop stopColor="#FFFFFF" />
            <stop offset="1" stopColor="#D8EEFF" />
          </linearGradient>
        </defs>
        <ellipse cx="288" cy="210" rx="150" ry="116" fill="url(#heat-core)" />
        <g stroke="#D7EAF7" strokeWidth="1">
          <path d="m55 310 225-120 225 120M55 270l225-120 225 120M55 230l225-120 225 120M95 340l115-220m-20 240 80-260m75 260 8-260m85 240-70-220" />
        </g>
        <path d="m94 313 190-101 185 101" stroke="#9CC8E8" strokeWidth="2" />
        <g stroke="#A8CDE9" strokeWidth="1.5" fill="url(#building-face)">
          <path d="M130 270v-83l34-18 34 18v83z" />
          <path d="M204 292V164l42-22 42 22v128z" />
          <path d="M294 294V125l48-25 48 25v169z" />
          <path d="M393 269v-98l35-19 35 19v98z" />
        </g>
        <g fill="#8CC9F4">
          <path d="M140 199h10v12h-10zm18-10h10v12h-10zm18 10h10v12h-10zm38-13h12v14h-12zm22-12h12v14h-12zm22 12h12v14h-12zm-62 38h12v14h-12zm22-12h12v14h-12zm22 12h12v14h-12zm51-73h12v14h-12zm24-13h12v14h-12zm24 13h12v14h-12zm-60 39h12v14h-12zm24-13h12v14h-12zm24 13h12v14h-12zm45 11h10v12h-10zm20-11h10v12h-10zm20 11h10v12h-10z" />
        </g>
        <g stroke="url(#city-grid)" strokeWidth="2">
          <path d="M64 320h432M80 287h400M100 254h360" opacity=".8" />
          <path d="m123 322 145-78m168 78-145-78" opacity=".55" />
        </g>
        <circle cx="285" cy="199" r="8" fill="#2998F4" stroke="#FFFFFF" strokeWidth="4" />
        <circle cx="285" cy="199" r="21" stroke="#2998F4" strokeOpacity=".35" strokeWidth="2" />
      </svg>

      <div className="absolute bottom-4 left-4 right-4 z-10 grid grid-cols-2 gap-2 sm:bottom-5 sm:left-5 sm:right-5 sm:grid-cols-3 sm:gap-3">
        <div className="hs-glass rounded-xl p-3">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted-text">Framework</p>
          <p className="mt-1 text-xs font-semibold text-primary-text sm:text-sm">Evidence-aware</p>
        </div>
        <div className="hs-glass rounded-xl p-3">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted-text">Data state</p>
          <p className="mt-1 text-xs font-semibold text-primary-text sm:text-sm">No live heat layer</p>
        </div>
        <div className="hs-glass hidden rounded-xl p-3 sm:block">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted-text">View mode</p>
          <p className="mt-1 text-sm font-semibold text-primary-text">Conceptual</p>
        </div>
      </div>
    </Card>
  );
}

export function HeroSection() {
  function scrollToSection(sectionId: string) {
    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    document.getElementById(sectionId)?.scrollIntoView({
      behavior: reducedMotion ? "auto" : "smooth",
    });
  }

  return (
    <section id="overview" className="relative overflow-hidden py-16 sm:py-20 lg:py-24">
      <div
        aria-hidden="true"
        className="absolute left-[-12rem] top-8 h-80 w-80 rounded-full bg-primary-blue/10 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="absolute right-[-10rem] top-16 h-72 w-72 rounded-full bg-secondary-blue/15 blur-3xl"
      />

      <div className="hs-page relative grid items-center gap-10 lg:grid-cols-[1.08fr_0.92fr]">
        <div>
          <Badge variant="purple" className="mb-6">
            Urban climate intelligence
          </Badge>
          <h1 className="hs-display max-w-4xl text-4xl font-bold leading-[1.02] text-slate-50 sm:text-6xl lg:text-[72px]">
            Understand Urban Heat.{" "}
            <span className="hs-gradient-text">Protect What Matters.</span>
          </h1>
          <p className="mt-6 max-w-2xl text-base leading-7 text-slate-300 sm:text-lg sm:leading-8">
            HeatShield AI is a decision-support prototype exploring how
            available heat-related indicators can support transparent,
            area-level planning. Its data coverage is limited, and its
            provisional assessment method is not a validated heat-risk
            prediction or an official warning service.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Button
              size="lg"
              onClick={() => {
                scrollToSection("capabilities");
              }}
            >
              View capabilities
              <span aria-hidden="true">→</span>
            </Button>
            <Button
              variant="secondary"
              size="lg"
              onClick={() => {
                scrollToSection("how-it-works");
              }}
            >
              Discover How It Works
            </Button>
          </div>
        </div>
        <HeatIntelligenceVisual />
      </div>
    </section>
  );
}
