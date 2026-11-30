import React, { useState } from 'react';
import {
  BookOpen,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  Moon,
  Sun,
  X,
} from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';
import { TabKey } from '../types/finance';

function KiraJeBrand({ tagline }: { tagline: string }) {
  return (
    <div className="flex items-center gap-3">
      <div className="w-9 h-9 rounded-xl bg-[#722F37] dark:bg-[#A63A48] text-white flex items-center justify-center shrink-0 shadow-xs">
        <svg viewBox="0 0 24 24" fill="none" className="w-5 h-5" aria-hidden="true">
          <path
            d="M5 14.5C5 11.2 7.7 8.5 11 8.5H13.5C15.9 8.5 17.8 6.8 18.2 4.5"
            stroke="currentColor"
            strokeWidth="2.1"
            strokeLinecap="round"
          />
          <path
            d="M5.8 18.5C7.6 16.4 10.3 15.2 13.2 15.2H15C17.2 15.2 19 13.4 19 11.2"
            stroke="#D4A373"
            strokeWidth="2.1"
            strokeLinecap="round"
          />
          <circle cx="11.5" cy="11.8" r="1.4" fill="currentColor" />
        </svg>
      </div>
      <div className="min-w-0 leading-tight">
        <div className="text-lg font-extrabold tracking-tight text-[#1F1A1C] dark:text-[#F4EFEA]">
          Kira<span className="text-[#722F37] dark:text-[#A63A48]">Je</span>
        </div>
        <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] font-medium truncate">
          {tagline}
        </p>
      </div>
    </div>
  );
}

export function SidebarLayout({ children }: { children: React.ReactNode }) {
  const {
    activeTab,
    setActiveTab,
    lang,
    setLang,
    t,
    theme,
    toggleTheme,
    summary,
    sellerProfile,
  } = useSuaraKira();

  const [drawerOpen, setDrawerOpen] = useState(false);

  const navItems: {
    key: TabKey;
    label: string;
    icon: typeof LayoutDashboard;
    badge?: number;
  }[] = [
    { key: 'dashboard', label: t.nav.dashboard, icon: LayoutDashboard },
    { key: 'chat', label: t.nav.chat, icon: MessageSquareText },
    {
      key: 'ledger',
      label: t.nav.ledger,
      icon: BookOpen,
      badge: summary.needsReviewCount > 0 ? summary.needsReviewCount : undefined,
    },
  ];

  const handleSelectTab = (key: TabKey) => {
    setActiveTab(key);
    setDrawerOpen(false);
  };

  const sidebarControls = (
    <div className="space-y-3 pt-4 border-t border-[#E7E2DD] dark:border-[#2E282C]">
      {/* Language Switch: EN / BM */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#6B5E62] dark:text-[#A89CA0]">
          {t.controls.language}
        </span>
        <div
          role="group"
          aria-label="Language toggle"
          className="inline-flex items-center p-0.5 rounded-lg bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C]"
        >
          <button
            type="button"
            onClick={() => setLang('en')}
            className={`px-2.5 py-1 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
              lang === 'en'
                ? 'bg-[#722F37] dark:bg-[#A63A48] text-white'
                : 'text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
            }`}
          >
            EN
          </button>
          <button
            type="button"
            onClick={() => setLang('bm')}
            className={`px-2.5 py-1 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
              lang === 'bm'
                ? 'bg-[#722F37] dark:bg-[#A63A48] text-white'
                : 'text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
            }`}
          >
            BM
          </button>
        </div>
      </div>

      {/* Eye-Comfort Light / Dark Theme Toggle */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#6B5E62] dark:text-[#A89CA0]">
          {t.controls.theme}
        </span>
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 min-h-[34px] rounded-lg bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C] text-xs font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] hover:border-[#722F37]/40 dark:hover:border-[#A63A48]/50 transition-colors cursor-pointer"
        >
          {theme === 'light' ? (
            <>
              <Moon className="w-3.5 h-3.5 text-[#722F37]" />
              <span>{t.controls.dark}</span>
            </>
          ) : (
            <>
              <Sun className="w-3.5 h-3.5 text-[#E2B485]" />
              <span>{t.controls.light}</span>
            </>
          )}
        </button>
      </div>

      {/* Business-only boundary note */}
      <div className="pt-2 text-[11px] text-[#6B5E62] dark:text-[#A89CA0] leading-snug space-y-0.5">
        <p className="font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] truncate">
          {sellerProfile.businessName}
        </p>
        <p>{t.controls.businessOnly}</p>
        <p className="text-[10px] text-[#6B5E62]/80 dark:text-[#A89CA0]/80 pt-0.5">
          KiraJe · {t.tagline}
        </p>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh bg-[#FAF8F6] dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] flex flex-col lg:flex-row">
      {/* Desktop Left Sidebar */}
      <aside className="no-print hidden lg:flex lg:flex-col lg:w-64 lg:fixed lg:inset-y-0 lg:left-0 bg-white dark:bg-[#1C191C] border-r border-[#E7E2DD] dark:border-[#2E282C] px-4 py-5 justify-between z-30">
        <div className="space-y-6">
          <div className="flex items-center justify-between gap-2">
            <KiraJeBrand tagline={t.tagline} />
          </div>

          <nav aria-label="Main navigation" className="space-y-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => handleSelectTab(item.key)}
                  className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 min-h-[44px] rounded-xl text-sm font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                    active
                      ? 'bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#F4EFEA]'
                      : 'text-[#6B5E62] dark:text-[#A89CA0] hover:bg-[#FAF8F6] dark:hover:bg-[#121113]/60 hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
                  }`}
                >
                  <span className="flex items-center gap-3">
                    <Icon
                      className={`w-4 h-4 shrink-0 ${
                        active ? 'text-[#722F37] dark:text-[#A63A48]' : ''
                      }`}
                    />
                    <span>{item.label}</span>
                  </span>
                  {item.badge !== undefined && (
                    <span className="text-xs font-mono font-bold text-[#B45309] dark:text-[#E08E45] tabular-nums">
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {sidebarControls}
      </aside>

      {/* Mobile Top Bar */}
      <header className="no-print lg:hidden sticky top-0 z-30 h-14 bg-white/95 dark:bg-[#1C191C]/95 backdrop-blur-md border-b border-[#E7E2DD] dark:border-[#2E282C] px-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
            className="min-h-[44px] min-w-[44px] -ml-2 flex items-center justify-center rounded-xl text-[#1F1A1C] dark:text-[#F4EFEA] hover:bg-[#FAF8F6] dark:hover:bg-[#121113] cursor-pointer shrink-0"
          >
            <Menu className="w-5 h-5" />
          </button>
          <span className="text-base font-extrabold tracking-tight text-[#1F1A1C] dark:text-[#F4EFEA] whitespace-nowrap">
            Kira<span className="text-[#722F37] dark:text-[#A63A48]">Je</span>
          </span>
        </div>

        {/* Quick EN/BM + Theme controls on mobile bar */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setLang(lang === 'en' ? 'bm' : 'en')}
            className="px-2.5 min-h-[36px] rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-[#FAF8F6] dark:bg-[#121113] text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA] cursor-pointer"
          >
            {lang === 'en' ? 'EN' : 'BM'}
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label="Toggle light or dark mode"
            className="min-h-[36px] min-w-[36px] flex items-center justify-center rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-[#FAF8F6] dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] cursor-pointer"
          >
            {theme === 'light' ? (
              <Moon className="w-4 h-4 text-[#722F37]" />
            ) : (
              <Sun className="w-4 h-4 text-[#E2B485]" />
            )}
          </button>
        </div>
      </header>

      {/* Mobile Collapsible Drawer */}
      {drawerOpen && (
        <div
          className="no-print lg:hidden fixed inset-0 z-50 flex"
          role="dialog"
          aria-modal="true"
        >
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-xs"
            onClick={() => setDrawerOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[85vw] bg-white dark:bg-[#1C191C] h-full border-r border-[#E7E2DD] dark:border-[#2E282C] p-5 flex flex-col justify-between shadow-2xl">
            <div className="space-y-6">
              <div className="flex items-center justify-between gap-2">
                <KiraJeBrand tagline={t.tagline} />
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Close menu"
                  className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-xl text-[#6B5E62] dark:text-[#A89CA0] hover:bg-[#FAF8F6] dark:hover:bg-[#121113] cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <nav aria-label="Mobile navigation" className="space-y-1.5">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => handleSelectTab(item.key)}
                      className={`w-full flex items-center justify-between gap-3 px-3.5 py-3 min-h-[46px] rounded-xl text-sm font-semibold transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#F4EFEA]'
                          : 'text-[#6B5E62] dark:text-[#A89CA0] hover:bg-[#FAF8F6] dark:hover:bg-[#121113]'
                      }`}
                    >
                      <span className="flex items-center gap-3">
                        <Icon
                          className={`w-4 h-4 shrink-0 ${
                            active ? 'text-[#722F37] dark:text-[#A63A48]' : ''
                          }`}
                        />
                        <span>{item.label}</span>
                      </span>
                      {item.badge !== undefined && (
                        <span className="text-xs font-mono font-bold text-[#B45309] dark:text-[#E08E45] tabular-nums">
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </nav>
            </div>

            {sidebarControls}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <main className="no-print flex-1 lg:pl-64 min-w-0">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-5 lg:py-7">
          {children}
        </div>
      </main>
    </div>
  );
}
