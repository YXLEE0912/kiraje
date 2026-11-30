/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { ChatTab } from './components/ChatTab';
import { DashboardTab } from './components/DashboardTab';
import { ExportReportModal } from './components/ExportReportModal';
import { LedgerTab } from './components/LedgerTab';
import { SidebarLayout } from './components/SidebarLayout';
import { Toast } from './components/Toast';
import { SuaraKiraProvider, useSuaraKira } from './context/SuaraKiraContext';

function SuaraKiraAppShell() {
  const { activeTab } = useSuaraKira();

  return (
    <>
      <SidebarLayout>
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
