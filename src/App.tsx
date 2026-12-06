/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { AlertTriangle, Loader2, RefreshCw, X } from 'lucide-react';
import { ChatTab } from './components/ChatTab';
import { DashboardTab } from './components/DashboardTab';
import { ExportReportModal } from './components/ExportReportModal';
import { LedgerTab } from './components/LedgerTab';
import { SidebarLayout } from './components/SidebarLayout';
import { Toast } from './components/Toast';
import { SuaraKiraProvider, useSuaraKira } from './context/SuaraKiraContext';

function SuaraKiraAppShell() {
  const {
    activeTab,
    apiError,
    clearApiError,
    refreshWorkspace,
    isLoadingData,
    t,
  } = useSuaraKira();

  return (
    <>
      <SidebarLayout>
        {apiError && (
          <div
            role="alert"
            className="mb-4 rounded-2xl border border-[#BE4756]/50 bg-[#F3E8EA] dark:bg-[#2D1B20] px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-sm"
          >
            <div className="flex items-start gap-2.5 min-w-0">
              <AlertTriangle className="w-4 h-4 text-[#722F37] dark:text-[#F87171] shrink-0 mt-0.5" />
              <p className="text-xs sm:text-sm font-semibold text-[#722F37] dark:text-[#F4EFEA] break-words">
                {apiError}
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0 self-end sm:self-auto">
              <button
                type="button"
                onClick={() => void refreshWorkspace()}
                disabled={isLoadingData}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[34px] rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] disabled:opacity-60 text-white text-xs font-semibold cursor-pointer"
              >
                {isLoadingData ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <RefreshCw className="w-3.5 h-3.5" />
                )}
                <span>{t.common.retry}</span>
              </button>
              <button
                type="button"
                onClick={clearApiError}
                aria-label={t.common.dismiss}
                className="p-1.5 rounded-lg text-[#722F37] dark:text-[#A89CA0] hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        {activeTab === 'dashboard' && <DashboardTab />}
        {activeTab === 'chat' && <ChatTab />}
        {activeTab === 'ledger' && <LedgerTab />}
      </SidebarLayout>

      <Toast />
      <ExportReportModal />
    </>
  );
}

export default function App() {
  return (
    <SuaraKiraProvider>
      <SuaraKiraAppShell />
    </SuaraKiraProvider>
  );
}
