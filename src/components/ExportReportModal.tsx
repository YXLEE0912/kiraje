import { useState } from 'react';
import {
  FileSpreadsheet,
  Loader2,
  Printer,
  Share2,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';
import { exportReport, NON_ADVISORY_DISCLAIMER } from '../services/api.js';

type ReportKind = 'monthly' | 'annual';

function fmt(val: number): string {
  return Number(val || 0).toLocaleString('en-MY', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export function ExportReportModal() {
  const {
    exportModalOpen,
    setExportModalOpen,
    transactions,
    summary,
    sellerProfile,
    showNotice,
  } = useSuaraKira();

  const [reportKind, setReportKind] = useState<ReportKind>('monthly');
  const [isExporting, setIsExporting] = useState<'csv' | 'pdf' | null>(null);

  if (!exportModalOpen) return null;

  // Receipt proofs (4-per-page grayscale grid)
  const receiptTransactions = (transactions || []).filter((t) => t.receiptId);
  const receiptPhotos = receiptTransactions.filter((t) => t.receiptImage);

  // Live P&L figures computed strictly from live backend summary & transactions
  const annualGrossSales = summary.moneyCollected;
  const currentInv = (summary.expenseBreakdown || [])
    .filter(
      (c) =>
        c.category === 'Inventory' ||
        c.category === 'Inventory Cost' ||
        c.category === 'Ingredients'
    )
    .reduce((sum, c) => sum + Number(c.amount || 0), 0);
  const currentPack =
    (summary.expenseBreakdown || []).find((c) => c.category === 'Packaging')
      ?.amount || 0;
  const currentUtil =
    (summary.expenseBreakdown || []).find((c) => c.category === 'Utilities')
      ?.amount || 0;

  const annualInventoryCost = currentInv;
  const annualPackaging = currentPack;
  const annualUtilities = currentUtil;
  const annualAllowableExpenses =
    annualInventoryCost + annualPackaging + annualUtilities;
  const statutoryBusinessProfit = annualGrossSales - annualAllowableExpenses;

  const annualReceiptIndex = receiptTransactions.map((t) => ({
    receiptId: t.receiptId || '#R-000',
    date: t.date,
    store: t.counterparty,
    category: t.expenseCategory || 'Inventory',
    amount: t.totalAmount,
  }));

  const handleDownloadPdf = () => {
    // Print the preview report itself — the downloaded PDF matches exactly
    // what the seller sees in this modal (monthly layout, branding, pages).
    setIsExporting('pdf');
    try {
      window.print();
      showNotice('Use "Save as PDF" in the print dialog to download the report.');
    } catch (err) {
      const msg =
        err instanceof Error && err.message
          ? err.message
          : 'Failed to open print dialog';
      showNotice(msg, 'merlot');
    } finally {
      setIsExporting(null);
    }
  };

  // Export CSV file download from backend endpoint
  const handleExportCsv = async () => {
    setIsExporting('csv');
    try {
      const { blob, filename } = await exportReport('csv');
      triggerBlobDownload(blob, filename);
      showNotice('Exported clean English CSV file from backend.');
    } catch (err) {
      const msg =
        err instanceof Error && err.message
          ? err.message
          : 'Failed to export CSV report';
      showNotice(msg, 'merlot');
    } finally {
      setIsExporting(null);
    }
  };

  // Share to WhatsApp via Web Share API (navigator.share) with fallback
  const handleShareWhatsApp = async () => {
    const title =
      reportKind === 'monthly'
        ? `KiraJe Monthly Cash Flow Report — ${sellerProfile.businessName}`
        : `KiraJe Annual Business P&L Summary — ${sellerProfile.businessName}`;
    const shareText =
      reportKind === 'monthly'
        ? `${title} (${sellerProfile.reportPeriodMonthly})\n• Cash Inflows Collected: RM ${fmt(
          summary.moneyCollected
        )}\n• Cash Outflows (Expenses): RM ${fmt(
          summary.recordedExpenses
        )}\n• Net Cash Flow: RM ${fmt(
          summary.cashAfterExpenses
        )}\n• Unpaid Customer Balance: RM ${fmt(
          summary.outstanding
        )}\n\n${NON_ADVISORY_DISCLAIMER}`
        : `${title} (${sellerProfile.reportPeriodAnnual})\n• Gross Business Sales: RM ${fmt(
          annualGrossSales
        )}\n• Allowable Business Expenses: RM ${fmt(
          annualAllowableExpenses
        )}\n• Statutory Business Profit: RM ${fmt(
          statutoryBusinessProfit
        )}\n\n${NON_ADVISORY_DISCLAIMER}`;

    if (typeof navigator !== 'undefined' && navigator.share) {
      try {
        await navigator.share({ title, text: shareText });
        return;
      } catch {
        // user cancelled or blocked in sandbox iframe -> fallback to clipboard
      }
    }

    try {
      await navigator.clipboard.writeText(shareText);
      showNotice('Report summary copied for WhatsApp sharing.');
    } catch {
      showNotice('Report ready — use Download PDF or Export CSV.', 'amber');
    }
  };

  return (
    <div
      className="export-modal-open fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-0 sm:p-4 overflow-y-auto print-only-container"
      onClick={() => setExportModalOpen(false)}
    >
      <div
        className="w-full max-w-4xl bg-[#FAF8F6] dark:bg-[#121113] sm:rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] shadow-2xl max-h-dvh sm:max-h-[92vh] flex flex-col overflow-hidden print-only-container"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Top Bar (Hidden on Print) */}
        <div className="no-print px-5 py-4 bg-white dark:bg-[#1C191C] border-b border-[#E7E2DD] dark:border-[#2E282C] flex flex-col sm:flex-row sm:items-center justify-between gap-3 shrink-0">
          <div>
            <h2 className="text-base sm:text-lg font-extrabold text-[#1F1A1C] dark:text-[#F4EFEA]">
              Export Business Reports (Clean English)
            </h2>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">
              Choose a universal report format — ready for PDF download, CSV export, or WhatsApp sharing.
            </p>
          </div>

          <button
            type="button"
            onClick={() => setExportModalOpen(false)}
            aria-label="Close export modal"
            className="self-end sm:self-auto min-h-[40px] min-w-[40px] flex items-center justify-center rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-white cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 2 Universal Report Option Cards + Action Buttons (Hidden on Print) */}
        <div className="no-print px-5 py-4 bg-white dark:bg-[#1C191C] border-b border-[#E7E2DD] dark:border-[#2E282C] space-y-3.5 shrink-0">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setReportKind('monthly')}
              className={`text-left p-3.5 rounded-xl border transition-all cursor-pointer ${reportKind === 'monthly'
                  ? 'bg-[#F3E8EA]/70 dark:bg-[#2D1B20] border-[#722F37] dark:border-[#A63A48]'
                  : 'bg-[#FAF8F6] dark:bg-[#121113] border-[#E7E2DD] dark:border-[#2E282C] hover:border-[#722F37]/40'
                }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                  1. Monthly Cash Flow &amp; Receipt Report
                </span>
                <span className="text-[11px] font-mono text-[#6B5E62] dark:text-[#A89CA0]">
                  ~1.2 MB PDF
                </span>
              </div>
              <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1 leading-snug">
                Best for monthly tracking, partners, or micro-financing applications (TEKUN, BSN, AIM).
              </p>
            </button>

            <button
              type="button"
              onClick={() => setReportKind('annual')}
              className={`text-left p-3.5 rounded-xl border transition-all cursor-pointer ${reportKind === 'annual'
                  ? 'bg-[#F3E8EA]/70 dark:bg-[#2D1B20] border-[#722F37] dark:border-[#A63A48]'
                  : 'bg-[#FAF8F6] dark:bg-[#121113] border-[#E7E2DD] dark:border-[#2E282C] hover:border-[#722F37]/40'
                }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                  2. Annual Business P&amp;L Summary
                </span>
                <span className="text-[11px] font-mono text-[#6B5E62] dark:text-[#A89CA0]">
                  Numbers-Only
                </span>
              </div>
              <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1 leading-snug">
                Best for year-end review and annual business tax filing (e.g., LHDN Form B).
              </p>
            </button>
          </div>

          {/* 1-Tap Action Buttons */}
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={isExporting !== null}
              onClick={() => void handleDownloadPdf()}
              className="inline-flex items-center justify-center gap-2 min-h-[42px] px-4 py-2 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] disabled:opacity-60 text-white text-xs sm:text-sm font-semibold transition-colors cursor-pointer"
            >
              {isExporting === 'pdf' ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Printer className="w-4 h-4" />
              )}
              <span>Download PDF</span>
            </button>
            <button
              type="button"
              disabled={isExporting !== null}
              onClick={() => void handleExportCsv()}
              className="inline-flex items-center justify-center gap-2 min-h-[42px] px-4 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] hover:bg-[#FAF8F6] dark:hover:bg-[#2D1B20] disabled:opacity-60 text-[#1F1A1C] dark:text-[#F4EFEA] text-xs sm:text-sm font-semibold transition-colors cursor-pointer"
            >
              {isExporting === 'csv' ? (
                <Loader2 className="w-4 h-4 animate-spin text-[#2D6A4F] dark:text-[#40916C]" />
              ) : (
                <FileSpreadsheet className="w-4 h-4 text-[#2D6A4F] dark:text-[#40916C]" />
              )}
              <span>Export CSV</span>
            </button>
            <button
              type="button"
              onClick={handleShareWhatsApp}
              className="inline-flex items-center justify-center gap-2 min-h-[42px] px-4 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] hover:bg-[#FAF8F6] dark:hover:bg-[#2D1B20] text-[#1F1A1C] dark:text-[#F4EFEA] text-xs sm:text-sm font-semibold transition-colors cursor-pointer"
            >
              <Share2 className="w-4 h-4 text-[#2D6A4F] dark:text-[#40916C]" />
              <span>Share to WhatsApp</span>
            </button>
          </div>
        </div>

        {/* Clean White Printable Document Preview (Always Crisp English Paper Style) */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-6 text-[#1F1A1C] print-only-container">
          {reportKind === 'monthly' ? (
            <>
              {/* PAGE 1: MONTHLY BUSINESS CASH FLOW STATEMENT */}
              <article className="bg-white border border-[#E7E2DD] rounded-2xl p-6 sm:p-8 space-y-6 shadow-xs print-only-container">
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 pb-5 border-b border-[#E7E2DD]">
                  <div className="space-y-1">
                    <p className="text-[11px] font-bold text-[#722F37] tracking-wide">
                      MONTHLY BUSINESS CASH FLOW &amp; RECEIPT REPORT · PAGE 1 OF 2
                    </p>
                    <h3 className="text-xl font-extrabold text-[#1F1A1C]">
                      {sellerProfile.businessName}
                    </h3>
                    <p className="text-xs text-[#6B5E62]">
                      Proprietor: <strong className="text-[#1F1A1C]">{sellerProfile.ownerAlias}</strong> · SSM: <strong className="text-[#1F1A1C]">{sellerProfile.ssmNumber}</strong>
                    </p>
                    <p className="text-xs text-[#6B5E62]">
                      Location: {sellerProfile.location} · Period: <strong>{sellerProfile.reportPeriodMonthly}</strong>
                    </p>
                  </div>
                  <div className="sm:text-right space-y-1 shrink-0">
                    <div className="inline-flex items-center gap-1.5 text-xs font-bold text-[#2D6A4F]">
                      <ShieldCheck className="w-4 h-4" />
                      <span>KiraJe Verified Cash Basis</span>
                    </div>
                    <p className="text-[11px] text-[#6B5E62]">
                      Currency: Malaysian Ringgit (MYR / RM)
                    </p>
                    <p className="text-[11px] text-[#6B5E62]">
                      Scope: Strictly Business Transactions
                    </p>
                  </div>
                </div>

                {/* Cash Flow Statement Table */}
                <table className="w-full text-left border-collapse text-xs sm:text-sm">
                  <thead>
                    <tr className="border-b-2 border-[#1F1A1C] text-[#1F1A1C]">
                      <th className="py-2.5 pr-4 font-bold">Cash Flow Statement Line Item</th>
                      <th className="py-2.5 pl-4 text-right font-bold whitespace-nowrap">
                        {sellerProfile.reportPeriodMonthly} (RM)
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E7E2DD] font-mono tabular-nums">
                    <tr className="bg-[#FAF8F6]">
                      <td colSpan={2} className="py-2 px-2 font-sans font-bold text-[#2D6A4F] text-xs">
                        A. Cash Inflows (Collected Business Sales Only)
                      </td>
                    </tr>
                    <tr>
                      <td className="py-2.5 pr-4 font-sans text-[#1F1A1C]">
                        Paid Customer Orders (DuitNow QR, TNG eWallet &amp; Deposits Collected)
                      </td>
                      <td className="py-2.5 pl-4 text-right font-bold text-[#2D6A4F]">
                        {fmt(summary.moneyCollected)}
                      </td>
                    </tr>

                    <tr className="bg-[#FAF8F6]">
                      <td colSpan={2} className="py-2 px-2 font-sans font-bold text-[#722F37] text-xs">
                        B. Cash Outflows (Allowable Business Operating Expenses)
                      </td>
                    </tr>
                    {(summary.expenseBreakdown || []).map((cat) => (
                      <tr key={cat.category}>
                        <td className="py-2 pr-4 pl-3 font-sans text-[#6B5E62]">
                          {cat.category === 'Inventory' ||
                            cat.category === 'Inventory Cost' ||
                            cat.category === 'Ingredients'
                            ? 'Inventory Cost Receipts'
                            : cat.category}
                        </td>
                        <td className="py-2 pl-4 text-right text-[#1F1A1C]">
                          {fmt(cat.amount)}
                        </td>
                      </tr>
                    ))}
                    <tr className="font-bold">
                      <td className="py-2.5 pr-4 font-sans text-[#1F1A1C]">
                        Total Cash Outflows (B)
                      </td>
                      <td className="py-2.5 pl-4 text-right text-[#722F37]">
                        ({fmt(summary.recordedExpenses)})
                      </td>
                    </tr>

                    <tr className="border-t-2 border-[#1F1A1C] bg-[#722F37] text-white">
                      <td className="py-3 px-2 font-sans font-bold">
                        C. Net Operating Cash Flow (A − B)
                      </td>
                      <td className="py-3 px-3 text-right font-extrabold">
                        RM {fmt(summary.cashAfterExpenses)}
                      </td>
                    </tr>
                  </tbody>
                </table>

                {/* Separated Unpaid Customer Balance Box */}
                <div className="rounded-xl bg-[#FAF8F6] border border-[#E7E2DD] p-4 text-xs space-y-1">
                  <p className="font-bold text-[#B45309]">
                    Memo — Unpaid Customer Balance (Excluded from Cash Inflows): RM{' '}
                    <span className="font-mono tabular-nums">{fmt(summary.outstanding)}</span>
                  </p>
                  <p className="text-[#6B5E62] leading-relaxed">
                    Unpaid balances across {summary.unpaidCount} pending customer orders are tracked separately and only recognized under Cash Inflows once actual settlement is received.
                  </p>
                </div>

                {/* Verified Transaction Log */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold text-[#1F1A1C]">
                    Verified Transaction Log ({transactions.length} Entries)
                  </h4>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="border-b border-[#E7E2DD] text-[#6B5E62]">
                          <th className="py-2 pr-2 font-semibold">Date</th>
                          <th className="py-2 px-2 font-semibold">Counterparty</th>
                          <th className="py-2 px-2 font-semibold">Verification Source</th>
                          <th className="py-2 px-2 text-right font-semibold">Paid / Cash (RM)</th>
                          <th className="py-2 pl-2 text-right font-semibold">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E7E2DD]/70">
                        {transactions.length === 0 ? (
                          <tr>
                            <td
                              colSpan={5}
                              className="py-4 text-center text-[#6B5E62]"
                            >
                              No transactions recorded yet.
                            </td>
                          </tr>
                        ) : (
                          transactions.map((tx) => (
                            <tr key={tx.id}>
                              <td className="py-2 pr-2 whitespace-nowrap text-[#6B5E62]">
                                {tx.date}
                              </td>
                              <td className="py-2 px-2 font-semibold text-[#1F1A1C]">
                                {tx.counterparty}
                              </td>
                              <td className="py-2 px-2 text-[#6B5E62] whitespace-nowrap">
                                {tx.inputMethodLabel}
                              </td>
                              <td
                                className={`py-2 px-2 text-right font-mono tabular-nums font-semibold whitespace-nowrap ${tx.type === 'sale' ? 'text-[#2D6A4F]' : 'text-[#722F37]'
                                  }`}
                              >
                                {tx.type === 'sale' ? '+' : '−'}
                                {fmt(tx.paidAmount)}
                              </td>
                              <td className="py-2 pl-2 text-right whitespace-nowrap text-[#6B5E62] capitalize">
                                {tx.needsReview ? 'Needs Review' : tx.paymentStatus}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </article>

              {/* PAGE 2: COMPRESSED 4-PER-PAGE GRAYSCALE RECEIPT THUMBNAIL GRID */}
              <article className="print-page-break bg-white border border-[#E7E2DD] rounded-2xl p-6 sm:p-8 space-y-5 shadow-xs print-only-container">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-4 border-b border-[#E7E2DD]">
                  <div>
                    <p className="text-[11px] font-bold text-[#722F37] tracking-wide">
                      RECEIPT APPENDIX · PAGE 2 OF 2
                    </p>
                    <h3 className="text-lg font-extrabold text-[#1F1A1C]">
                      Compressed Grayscale Inventory Cost &amp; Expense Receipt Proofs (4-per-Page WhatsApp-Ready Grid)
                    </h3>
                  </div>
                  <span className="text-xs font-mono text-[#6B5E62]">
                    Est. File Size: ~1.2 MB
                  </span>
                </div>

                {receiptPhotos.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#E7E2DD] p-6 text-center text-xs text-[#6B5E62]">
                    No receipt images attached for this period yet.
                  </div>
                ) : (
                  <div className="grid grid-cols-2 gap-4">
                    {receiptPhotos.slice(0, 4).map((rcpt) => (
                      <div
                        key={rcpt.id}
                        className="rounded-xl border border-[#E7E2DD] p-3 bg-[#FAF8F6] space-y-2"
                      >
                        <div className="aspect-[3/4] max-h-60 w-full overflow-hidden rounded-lg border border-[#E7E2DD] bg-white">
                          <img
                            src={rcpt.receiptImage!}
                            alt={`Grayscale receipt ${rcpt.receiptId}`}
                            referrerPolicy="no-referrer"
                            className="w-full h-full object-cover grayscale contrast-110"
                          />
                        </div>
                        <div className="text-xs space-y-0.5">
                          <div className="flex items-center justify-between font-mono font-bold text-[#1F1A1C]">
                            <span>{rcpt.receiptId}</span>
                            <span>RM {fmt(rcpt.totalAmount)}</span>
                          </div>
                          <p className="font-semibold text-[#1F1A1C] truncate">
                            {rcpt.counterparty}
                          </p>
                          <p className="text-[11px] text-[#6B5E62]">
                            {rcpt.date} · {rcpt.expenseCategory}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <footer className="pt-4 border-t border-[#E7E2DD] text-[11px] text-[#6B5E62] leading-relaxed space-y-1">
                  <p className="font-semibold text-[#1F1A1C]">
                    KiraJe — Snap. Verify. Settle. Track. Grow.
                  </p>
                  <p>
                    <strong className="text-[#1F1A1C]">Disclaimer:</strong>{' '}
                    {NON_ADVISORY_DISCLAIMER}
                  </p>
                </footer>
              </article>
            </>
          ) : (
            /* ANNUAL BUSINESS P&L SUMMARY (LIGHTWEIGHT NUMBERS-ONLY, NO HEAVY IMAGES) */
            <article className="bg-white border border-[#E7E2DD] rounded-2xl p-6 sm:p-8 space-y-6 shadow-xs print-only-container">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 pb-5 border-b border-[#E7E2DD]">
                <div className="space-y-1">
                  <p className="text-[11px] font-bold text-[#722F37] tracking-wide">
                    ANNUAL BUSINESS PROFIT &amp; LOSS SUMMARY · LIGHTWEIGHT NUMBERS-ONLY
                  </p>
                  <h3 className="text-xl font-extrabold text-[#1F1A1C]">
                    {sellerProfile.businessName}
                  </h3>
                  <p className="text-xs text-[#6B5E62]">
                    Proprietor: <strong className="text-[#1F1A1C]">{sellerProfile.ownerAlias}</strong> · SSM: <strong className="text-[#1F1A1C]">{sellerProfile.ssmNumber}</strong>
                  </p>
                  <p className="text-xs text-[#6B5E62]">
                    Basis Period: <strong>{sellerProfile.reportPeriodAnnual}</strong> · Business-Only Income &amp; Expenses
                  </p>
                </div>
                <div className="sm:text-right text-xs text-[#6B5E62]">
                  <p className="font-semibold text-[#2D6A4F]">
                    Prepared for Year-End Review &amp; LHDN Form B
                  </p>
                  <p className="text-[11px] mt-0.5">
                    Zero personal tax reliefs or private data included
                  </p>
                </div>
              </div>

              {/* Numbers-only P&L Table */}
              <table className="w-full text-left border-collapse text-xs sm:text-sm">
                <thead>
                  <tr className="border-b-2 border-[#1F1A1C] text-[#1F1A1C]">
                    <th className="py-2.5 pr-4 font-bold">Annual Business P&amp;L Statement</th>
                    <th className="py-2.5 pl-4 text-right font-bold whitespace-nowrap">
                      YTD 2026 (RM)
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E7E2DD] font-mono tabular-nums">
                  <tr>
                    <td className="py-3 pr-4 font-sans font-bold text-[#1F1A1C]">
                      Gross Business Sales (Collected Revenue)
                    </td>
                    <td className="py-3 pl-4 text-right font-bold text-[#2D6A4F]">
                      {fmt(annualGrossSales)}
                    </td>
                  </tr>

                  <tr className="bg-[#FAF8F6]">
                    <td colSpan={2} className="py-2 px-2 font-sans font-bold text-[#722F37] text-xs">
                      Less: Allowable Business Expenses
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 pl-3 font-sans text-[#6B5E62]">
                      Inventory Cost Receipts &amp; Stock Purchases
                    </td>
                    <td className="py-2 pl-4 text-right text-[#1F1A1C]">
                      {fmt(annualInventoryCost)}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 pl-3 font-sans text-[#6B5E62]">
                      Packaging, Containers &amp; Labeling
                    </td>
                    <td className="py-2 pl-4 text-right text-[#1F1A1C]">
                      {fmt(annualPackaging)}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-4 pl-3 font-sans text-[#6B5E62]">
                      Dedicated Business Utilities &amp; Supplies
                    </td>
                    <td className="py-2 pl-4 text-right text-[#1F1A1C]">
                      {fmt(annualUtilities)}
                    </td>
                  </tr>
                  <tr className="font-bold">
                    <td className="py-2.5 pr-4 font-sans text-[#1F1A1C]">
                      Total Allowable Business Expenses
                    </td>
                    <td className="py-2.5 pl-4 text-right text-[#722F37]">
                      ({fmt(annualAllowableExpenses)})
                    </td>
                  </tr>

                  <tr className="border-t-2 border-[#1F1A1C] bg-[#722F37] text-white">
                    <td className="py-3 px-2 font-sans font-bold">
                      Statutory Business Profit (Gross Sales − Allowable Expenses)
                    </td>
                    <td className="py-3 px-3 text-right font-extrabold">
                      RM {fmt(statutoryBusinessProfit)}
                    </td>
                  </tr>
                </tbody>
              </table>

              {/* Receipt Index Table (NO Heavy Images) */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-[#1F1A1C]">
                    Inventory Cost &amp; Expense Receipt Index (Digital Proofs Archived Separately)
                  </h4>
                  <span className="text-[11px] text-[#6B5E62]">
                    No images embedded · Instant lightweight print
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-[#E7E2DD] text-[#6B5E62]">
                        <th className="py-2 pr-2 font-semibold">Receipt ID</th>
                        <th className="py-2 px-2 font-semibold">Date</th>
                        <th className="py-2 px-2 font-semibold">Store / Supplier</th>
                        <th className="py-2 px-2 font-semibold">Category</th>
                        <th className="py-2 pl-2 text-right font-semibold">Amount (RM)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E7E2DD]/70">
                      {annualReceiptIndex.length === 0 ? (
                        <tr>
                          <td
                            colSpan={5}
                            className="py-4 text-center text-[#6B5E62]"
                          >
                            No receipts recorded yet.
                          </td>
                        </tr>
                      ) : (
                        annualReceiptIndex.map((row) => (
                          <tr key={`${row.receiptId}-${row.date}`}>
                            <td className="py-2 pr-2 font-mono font-bold text-[#722F37] whitespace-nowrap">
                              {row.receiptId}
                            </td>
                            <td className="py-2 px-2 text-[#6B5E62] whitespace-nowrap">
                              {row.date}
                            </td>
                            <td className="py-2 px-2 font-medium text-[#1F1A1C]">
                              {row.store}
                            </td>
                            <td className="py-2 px-2 text-[#6B5E62]">
                              {row.category}
                            </td>
                            <td className="py-2 pl-2 text-right font-mono tabular-nums font-semibold text-[#1F1A1C] whitespace-nowrap">
                              {fmt(row.amount)}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              <footer className="pt-4 border-t border-[#E7E2DD] text-[11px] text-[#6B5E62] leading-relaxed space-y-1">
                <p className="font-semibold text-[#1F1A1C]">
                  KiraJe — Snap. Verify. Settle. Track. Grow.
                </p>
                <p>
                  <strong className="text-[#1F1A1C]">Disclaimer:</strong>{' '}
                  {NON_ADVISORY_DISCLAIMER}
                </p>
              </footer>
            </article>
          )}
        </div>
      </div>
    </div>
  );
}
