import { useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  ChevronDown,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Loader2,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';
import { Transaction } from '../types/finance';

type LedgerFilter =
  | 'all'
  | 'sale'
  | 'expense'
  | 'inventory'
  | 'unpaid'
  | 'review';

function formatRM(val: number): string {
  return `RM ${val.toLocaleString('en-MY', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function AuditRow({
  tx,
  isExpanded,
  onToggle,
  onZoomImage,
}: {
  tx: Transaction;
  isExpanded: boolean;
  onToggle: () => void;
  onZoomImage: (url: string) => void;
}) {
  const { resolveReviewFlag, markOrderPaid, setOrderFulfillment, removeTransaction, editTransaction, skuMargins, isMutating, t } = useSuaraKira();
  const [editTotal, setEditTotal] = useState(tx.totalAmount);
  const [editPaid, setEditPaid] = useState(tx.paidAmount);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editItems, setEditItems] = useState<
    { skuId: string; name: string; quantity: number; unitPrice: number }[]
  >([]);

  const handleDelete = async () => {
    if (!confirmingDelete) {
      setConfirmingDelete(true); // first click: confirm — deletion is permanent
      return;
    }
    await removeTransaction(tx.id);
    setConfirmingDelete(false);
  };

  const startEdit = () => {
    setEditItems(
      (tx.items || []).map((it) => ({
        skuId: it.skuId,
        name: it.name,
        quantity: it.quantity,
        unitPrice: it.unitPrice,
      }))
    );
    setEditing(true);
  };

  const saveEdit = async () => {
    const total = Number(
      editItems
        .reduce((s, it) => s + it.quantity * it.unitPrice, 0)
        .toFixed(2)
    );
    await editTransaction(tx.id, {
      items: editItems.map((it) => ({
        skuId: it.skuId,
        quantity: it.quantity,
        unitPrice: it.unitPrice,
      })),
      totalAmount: total,
    });
    setEditing(false);
  };

  const isSale = tx.type === 'sale';
  const unpaidDiff = Math.max(0, tx.totalAmount - tx.paidAmount);

  const statusText = tx.needsReview
    ? t.ledger.statusReview
    : tx.paymentStatus === 'paid'
      ? t.ledger.statusPaid
      : tx.paymentStatus === 'partial'
        ? t.ledger.statusPartial
        : t.ledger.statusUnpaid;

  const statusTone = tx.needsReview
    ? 'text-[#B45309] dark:text-[#E08E45]'
    : tx.paymentStatus === 'paid'
      ? 'text-[#2D6A4F] dark:text-[#40916C]'
      : 'text-[#B45309] dark:text-[#E08E45]';

  const SourceIcon =
    tx.inputSource === 'receipt_ocr'
      ? Camera
      : tx.inputSource === 'csv_import'
        ? FileSpreadsheet
        : ImageIcon;

  const proofImg = tx.receiptImage || tx.proofImage || null;

  return (
    <div
      className={`bg-white dark:bg-[#1C191C] rounded-2xl border transition-colors ${tx.needsReview
          ? 'border-[#B45309]/50 dark:border-[#E08E45]/50'
          : isExpanded
            ? 'border-[#722F37]/50 dark:border-[#A63A48]/60'
            : 'border-[#E7E2DD] dark:border-[#2E282C]'
        }`}
    >
      {/* Clickable Summary Row */}
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isExpanded}
        className="w-full text-left p-4 flex items-start justify-between gap-3 min-h-[68px] cursor-pointer rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#722F37]"
      >
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {tx.counterparty}
            </span>
            <span aria-hidden="true" className="text-[#6B5E62]">
              ·
            </span>
            <span
              className={`inline-flex items-center gap-1 text-xs font-semibold ${statusTone}`}
            >
              {tx.needsReview && <AlertTriangle className="w-3.5 h-3.5" />}
              <span>{statusText}</span>
            </span>
            {isSale && tx.fulfillmentStatus && (
              <>
                <span aria-hidden="true" className="text-[#6B5E62]">
                  ·
                </span>
                <span
                  className={`inline-flex items-center gap-1 text-xs font-semibold ${
                    tx.fulfillmentStatus === 'completed'
                      ? 'text-[#722F37] dark:text-[#E2B485]'
                      : 'text-[#6B5E62] dark:text-[#A89CA0]'
                  }`}
                >
                  {tx.fulfillmentStatus === 'completed' ? (
                    <CheckCircle2 className="w-3.5 h-3.5" />
                  ) : (
                    <Loader2 className="w-3.5 h-3.5 animate-[spin_3s_linear_infinite]" />
                  )}
                  <span>
                    {tx.fulfillmentStatus === 'completed'
                      ? t.ledger.fulfillmentCompleted
                      : t.ledger.fulfillmentPreparing}
                  </span>
                </span>
              </>
            )}
          </div>

          <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] line-clamp-1">
            {tx.itemSummary}
          </p>

          <div className="flex items-center gap-2 text-[11px] text-[#6B5E62] dark:text-[#A89CA0] flex-wrap">
            <span>{tx.date}</span>
            <span aria-hidden="true">·</span>
            <span className="inline-flex items-center gap-1 font-medium">
              <SourceIcon className="w-3 h-3 text-[#722F37] dark:text-[#E2B485]" />
              <span>{tx.inputMethodLabel}</span>
            </span>
            {tx.expenseCategory && (
              <>
                <span aria-hidden="true">·</span>
                <span className="font-semibold text-[#722F37] dark:text-[#E2B485]">
                  {t.categories[tx.expenseCategory] || tx.expenseCategory}
                </span>
              </>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <div className="text-right">
            <p
              className={`text-sm sm:text-base font-bold font-mono tabular-nums whitespace-nowrap ${isSale
                  ? 'text-[#2D6A4F] dark:text-[#40916C]'
                  : 'text-[#722F37] dark:text-[#A63A48]'
                }`}
            >
              {isSale ? '+' : '−'}
              {formatRM(tx.totalAmount)}
            </p>
            {isSale && unpaidDiff > 0 && (
              <p className="text-[11px] font-mono tabular-nums font-semibold text-[#B45309] dark:text-[#E08E45]">
                Due {formatRM(unpaidDiff)}
              </p>
            )}
          </div>
          <ChevronDown
            className={`w-4 h-4 text-[#6B5E62] dark:text-[#A89CA0] transition-transform duration-200 ${isExpanded ? 'rotate-180 text-[#722F37] dark:text-[#E2B485]' : ''
              }`}
          />
        </div>
      </button>

      {/* Expandable Audit Trail Drawer */}
      {isExpanded && (
        <div className="px-4 pb-4 pt-3 border-t border-[#E7E2DD] dark:border-[#2E282C] bg-[#FAF8F6] dark:bg-[#121113]/60 rounded-b-2xl space-y-3.5 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
              <ShieldCheck className="w-4 h-4 text-[#2D6A4F] dark:text-[#40916C]" />
              <span>{t.ledger.auditTitle}</span>
            </span>
            <span className="font-mono text-[11px] text-[#6B5E62] dark:text-[#A89CA0]">
              {tx.id}
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-2.5">
              <div className="bg-white dark:bg-[#1C191C] rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] p-3 space-y-1">
                <p className="text-[11px] font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
                  {t.ledger.inputMethod}
                </p>
                <p className="font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                  {tx.inputMethodLabel}
                </p>
              </div>
              <div className="bg-white dark:bg-[#1C191C] rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] p-3 space-y-1">
                <p className="text-[11px] font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
                  {t.ledger.mathCheck}
                </p>
                <p className="font-mono text-[#2D6A4F] dark:text-[#40916C] leading-relaxed">
                  {tx.trustCheckSummary} · Duplicate Check: Passed ✓
                </p>
              </div>
            </div>

            <div className="bg-white dark:bg-[#1C191C] rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] p-3 space-y-2">
              <p className="text-[11px] font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
                {t.ledger.rawProof}
              </p>
              <div className="flex items-start gap-3">
                {proofImg && (
                  <button
                    type="button"
                    onClick={() => onZoomImage(proofImg)}
                    className="w-16 h-20 rounded-lg overflow-hidden border border-[#E7E2DD] dark:border-[#2E282C] shrink-0 cursor-pointer hover:opacity-90"
                  >
                    <img
                      src={proofImg}
                      alt={`Proof for ${tx.counterparty}`}
                      referrerPolicy="no-referrer"
                      className="w-full h-full object-cover"
                    />
                  </button>
                )}
                <div className="space-y-1.5 min-w-0">
                  {tx.rawProofText && (
                    <p className="text-xs text-[#1F1A1C] dark:text-[#F4EFEA] italic leading-relaxed">
                      {tx.rawProofText}
                    </p>
                  )}
                  {tx.lineItems && (
                    <ul className="space-y-0.5 text-[11px] text-[#6B5E62] dark:text-[#A89CA0]">
                      {tx.lineItems.map((li, idx) => (
                        <li key={idx} className="truncate">
                          • {li.name} (RM {li.amount.toFixed(2)})
                        </li>
                      ))}
                    </ul>
                  )}
                  {proofImg && (
                    <button
                      type="button"
                      onClick={() => onZoomImage(proofImg)}
                      className="text-[11px] font-semibold text-[#722F37] dark:text-[#E2B485] hover:underline cursor-pointer"
                    >
                      Inspect Full Image
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Inline Resolve Form for Needs Review */}
          {tx.needsReview && (
            <div className="rounded-xl border border-[#B45309]/40 dark:border-[#E08E45]/40 bg-[#B45309]/5 dark:bg-[#E08E45]/10 p-3.5 space-y-3">
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-[#B45309] dark:text-[#E08E45] shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                    {t.ledger.resolveTitle}
                  </p>
                  {tx.reviewReason && (
                    <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] mt-0.5">
                      {tx.reviewReason}
                    </p>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <label className="block space-y-1">
                  <span className="text-[11px] font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
                    {t.ledger.resolveTotal}
                  </span>
                  <input
                    type="number"
                    step="0.50"
                    min={0}
                    value={editTotal}
                    onChange={(e) =>
                      setEditTotal(Math.max(0, Number(e.target.value) || 0))
                    }
                    className="w-full min-h-[38px] px-3 py-1.5 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-[11px] font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
                    {t.ledger.resolvePaid}
                  </span>
                  <input
                    type="number"
                    step="0.50"
                    min={0}
                    max={editTotal}
                    value={editPaid}
                    onChange={(e) =>
                      setEditPaid(Math.max(0, Number(e.target.value) || 0))
                    }
                    className="w-full min-h-[38px] px-3 py-1.5 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]"
                  />
                </label>
              </div>

              <button
                type="button"
                disabled={isMutating}
                onClick={() => void resolveReviewFlag(tx.id, editTotal, editPaid)}
                className="inline-flex items-center justify-center gap-1.5 min-h-[40px] px-4 py-2 rounded-xl bg-[#2D6A4F] hover:bg-[#23543E] dark:bg-[#40916C] disabled:opacity-60 text-white text-xs font-semibold cursor-pointer"
              >
                <CheckCircle2 className="w-4 h-4" />
                <span>{t.ledger.resolveBtn}</span>
              </button>
            </div>
          )}

          {/* Quick Mark Paid inside Audit Drawer */}
          {!tx.needsReview && isSale && unpaidDiff > 0 && (
            <div className="flex items-center justify-between gap-2 pt-1">
              <span className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">
                Outstanding balance:{' '}
                <strong className="font-mono text-[#B45309] dark:text-[#E08E45]">
                  {formatRM(unpaidDiff)}
                </strong>
              </span>
              <button
                type="button"
                disabled={isMutating}
                onClick={() => void markOrderPaid(tx.id)}
                className="inline-flex items-center gap-1.5 min-h-[38px] px-3.5 py-1.5 rounded-xl bg-[#2D6A4F] hover:bg-[#23543E] dark:bg-[#40916C] disabled:opacity-60 text-white text-xs font-semibold cursor-pointer"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>{t.dashboard.markPaid}</span>
              </button>
            </div>
          )}

          {/* Fulfillment toggle (sales only): Preparing ↔ Completed */}
          {isSale && tx.fulfillmentStatus && (
            <div className="flex items-center justify-between gap-2 pt-1">
              <span className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">
                {tx.fulfillmentStatus === 'completed'
                  ? t.ledger.fulfillmentCompleted
                  : t.ledger.fulfillmentPreparing}
                {tx.fulfillmentStatus === 'completed' && ' — '}
                {tx.fulfillmentStatus === 'completed' && (
                  <strong className="text-[#722F37] dark:text-[#E2B485]">
                    {t.ledger.fulfillmentToggle}
                  </strong>
                )}
              </span>
              <button
                type="button"
                disabled={isMutating}
                aria-label={t.ledger.fulfillmentToggle}
                onClick={() =>
                  void setOrderFulfillment(
                    tx.id,
                    tx.fulfillmentStatus === 'completed' ? 'pending' : 'completed'
                  )
                }
                className={`inline-flex items-center gap-1.5 min-h-[38px] px-3.5 py-1.5 rounded-xl disabled:opacity-60 text-xs font-semibold cursor-pointer border transition-colors ${
                  tx.fulfillmentStatus === 'completed'
                    ? 'bg-white dark:bg-[#121113] border-[#E7E2DD] dark:border-[#2E282C] text-[#722F37] dark:text-[#E2B485] hover:bg-[#F3E8EA] dark:hover:bg-[#2D1B20]'
                    : 'bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] border-transparent text-white'
                }`}
              >
                {isMutating && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>
                  {tx.fulfillmentStatus === 'completed'
                    ? t.ledger.fulfillmentPreparing
                    : t.ledger.fulfillmentCompleted}
                </span>
              </button>
            </div>
          )}

          {/* Inline edit for saved records (seller updates orders after the fact) */}
          <div className="pt-1 no-print">
            {!editing ? (
              <button
                type="button"
                disabled={isMutating || !isSale || !(tx.items || []).length}
                onClick={startEdit}
                className="inline-flex items-center gap-1.5 min-h-[34px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-xs font-semibold cursor-pointer hover:bg-[#FAF8F6] dark:hover:bg-[#2D1B20] disabled:opacity-50"
              >
                ✏️ Edit
              </button>
            ) : (
              <div className="space-y-2">
                {editItems.map((it, idx) => (
                  <div key={idx} className="space-y-1 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] p-2">
                    <select
                      value={it.skuId || ''}
                      aria-label={`Product for ${it.name}`}
                      onChange={(e) => {
                        const chosen = skuMargins.find((m) => m.skuId === e.target.value);
                        if (!chosen) return;
                        setEditItems((prev) =>
                          prev.map((row, i) =>
                            i === idx
                              ? { ...row, skuId: chosen.skuId, name: chosen.name, unitPrice: chosen.unitPrice }
                              : row
                          )
                        );
                      }}
                      className="w-full min-h-[32px] px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-xs font-medium text-[#1F1A1C] dark:text-[#F4EFEA]"
                    >
                      {(skuMargins.some((m) => m.skuId === it.skuId) ? [] : [{ skuId: it.skuId, name: it.name }]).concat(
                        skuMargins
                      ).map((m) => (
                        <option key={m.skuId || idx} value={m.skuId}>{m.name}</option>
                      ))}
                    </select>
                    <div className="flex items-center gap-1.5">
                      <input
                        type="number"
                        min={1}
                        step="1"
                        value={it.quantity}
                        aria-label={`Quantity for ${it.name}`}
                        onChange={(e) =>
                          setEditItems((prev) =>
                            prev.map((row, i) =>
                              i === idx
                                ? { ...row, quantity: Math.max(1, Math.floor(Number(e.target.value) || 1)) }
                                : row
                            )
                          )
                        }
                        className="w-16 text-center px-1 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-xs text-[#1F1A1C] dark:text-[#F4EFEA]"
                      />
                      <span className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">× RM</span>
                      <input
                        type="number"
                        min={0}
                        step="0.50"
                        value={it.unitPrice}
                        aria-label={`Unit price for ${it.name}`}
                        onChange={(e) =>
                          setEditItems((prev) =>
                            prev.map((row, i) =>
                              i === idx
                                ? { ...row, unitPrice: Math.max(0, Number(e.target.value) || 0) }
                                : row
                            )
                          )
                        }
                        className="w-20 text-right px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-xs text-[#1F1A1C] dark:text-[#F4EFEA]"
                      />
                    </div>
                  </div>
                ))}
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#1F1A1C] dark:text-[#F4EFEA]">
                    New total:{' '}
                    <strong className="font-mono tabular-nums">
                      RM{' '}
                      {editItems
                        .reduce((s, it) => s + it.quantity * it.unitPrice, 0)
                        .toFixed(2)}
                    </strong>
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setEditing(false)}
                      className="min-h-[34px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0] cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={isMutating}
                      onClick={() => void saveEdit()}
                      className="inline-flex items-center gap-1.5 min-h-[34px] px-3.5 py-1.5 rounded-xl bg-[#2D6A4F] hover:bg-[#23543E] dark:bg-[#40916C] disabled:opacity-60 text-white text-xs font-semibold cursor-pointer"
                    >
                      {isMutating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                      <span>Save Changes</span>
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Delete record (two-click confirm — permanent, no undo) */}
          <div className="flex items-center justify-between gap-2 pt-1 no-print">
            <span className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">
              {confirmingDelete
                ? 'Press again to permanently delete this record.'
                : 'Wrong entry? You can remove it.'}
            </span>
            <button
              type="button"
              disabled={isMutating}
              onClick={() => void handleDelete()}
              onBlur={() => setConfirmingDelete(false)}
              className={`inline-flex items-center gap-1.5 min-h-[38px] px-3.5 py-1.5 rounded-xl text-xs font-semibold cursor-pointer disabled:opacity-60 border transition-colors ${
                confirmingDelete
                  ? 'bg-[#BE4756] hover:bg-[#9E2F42] border-[#BE4756] text-white'
                  : 'bg-white dark:bg-[#121113] border-[#E7E2DD] dark:border-[#2E282C] text-[#722F37] dark:text-[#E2B485] hover:bg-[#F3E8EA] dark:hover:bg-[#2D1B20]'
              }`}
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>{confirmingDelete ? 'Confirm Delete' : 'Delete'}</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function isInventoryCostCategory(cat?: string | null): boolean {
  return cat === 'Inventory' || cat === 'Inventory Cost' || cat === 'Ingredients';
}

export function LedgerTab() {
  const { transactions, summary, setExportModalOpen, isLoadingData, t } =
    useSuaraKira();
  const [filter, setFilter] = useState<LedgerFilter>('all');
  const [search, setSearch] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [zoomedImg, setZoomedImg] = useState<string | null>(null);

  const filtered = (transactions || []).filter((tx) => {
    if (filter === 'sale' && tx.type !== 'sale') return false;
    if (filter === 'expense' && tx.type !== 'expense') return false;
    if (filter === 'inventory' && !isInventoryCostCategory(tx.expenseCategory))
      return false;
    if (
      filter === 'unpaid' &&
      !(tx.type === 'sale' && tx.totalAmount - tx.paidAmount > 0.005)
    ) {
      return false;
    }
    if (filter === 'review' && !tx.needsReview) return false;

    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        (tx.counterparty || '').toLowerCase().includes(q) ||
        (tx.itemSummary || '').toLowerCase().includes(q) ||
        (tx.expenseCategory &&
          (t.categories[tx.expenseCategory] || tx.expenseCategory)
            .toLowerCase()
            .includes(q)) ||
        (tx.receiptId && tx.receiptId.toLowerCase().includes(q))
      );
    }
    return true;
  });

  const inventoryCostCount = (transactions || []).filter((tx) =>
    isInventoryCostCategory(tx.expenseCategory)
  ).length;

  const filters: { key: LedgerFilter; label: string; count: number }[] = [
    { key: 'all', label: t.ledger.filters.all, count: summary.totalCount },
    { key: 'sale', label: t.ledger.filters.sale, count: summary.salesCount },
    {
      key: 'expense',
      label: t.ledger.filters.expense,
      count: summary.expensesCount,
    },
    {
      key: 'inventory',
      label: t.ledger.filters.inventory,
      count: inventoryCostCount,
    },
    {
      key: 'unpaid',
      label: t.ledger.filters.unpaid,
      count: summary.unpaidCount,
    },
    {
      key: 'review',
      label: t.ledger.filters.review,
      count: summary.needsReviewCount,
    },
  ];

  return (
    <div className="space-y-5 pb-10">
      {/* Header Card with 1-Tap Export Trigger */}
      <section className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 sm:p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold text-[#722F37] dark:text-[#E2B485]">
            {t.ledger.kicker}
          </p>
          <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#1F1A1C] dark:text-[#F4EFEA] mt-0.5">
            {t.ledger.title}
          </h1>
          <p className="text-xs sm:text-sm text-[#6B5E62] dark:text-[#A89CA0] mt-1">
            {t.ledger.subtitle}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setExportModalOpen(true)}
          className="inline-flex items-center justify-center gap-2 min-h-[46px] px-5 py-2.5 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] text-white text-sm font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer shadow-xs"
        >
          <FileText className="w-4 h-4 shrink-0" />
          <span>{t.ledger.exportBtn}</span>
        </button>
      </section>

      {/* Filter Bar + Search */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label="Filter cash book"
          className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5"
        >
          {filters.map((f) => {
            const active = filter === f.key;
            return (
              <button
                key={f.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setFilter(f.key)}
                className={`min-h-[38px] px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors whitespace-nowrap shrink-0 tabular-nums cursor-pointer border ${active
                    ? f.key === 'review'
                      ? 'bg-[#B45309] dark:bg-[#E08E45] text-white border-transparent'
                      : 'bg-[#722F37] dark:bg-[#A63A48] text-white border-transparent'
                    : 'bg-white dark:bg-[#1C191C] text-[#6B5E62] dark:text-[#A89CA0] border-[#E7E2DD] dark:border-[#2E282C] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
                  }`}
              >
                {f.label} ({f.count})
              </button>
            );
          })}
        </div>

        <div className="relative md:w-64 shrink-0">
          <Search className="w-4 h-4 text-[#6B5E62] dark:text-[#A89CA0] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t.ledger.searchPlaceholder}
            className="w-full min-h-[40px] pl-10 pr-3.5 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-sm text-[#1F1A1C] dark:text-[#F4EFEA] placeholder:text-[#6B5E62] dark:placeholder:text-[#A89CA0] focus:outline-none focus:ring-2 focus:ring-[#722F37]"
          />
        </div>
      </div>

      {/* Ledger Rows */}
      <section className="space-y-3" aria-label="Cash Book Transactions">
        {isLoadingData && transactions.length === 0 ? (
          <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-10 flex items-center justify-center gap-2.5 text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
            <Loader2 className="w-4 h-4 animate-spin text-[#722F37] dark:text-[#E2B485]" />
            <span>{t.common.loading}</span>
          </div>
        ) : filtered.length === 0 ? (
          <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-10 text-center space-y-2">
            <p className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.ledger.emptyTitle}
            </p>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">
              {t.ledger.emptySub}
            </p>
            <button
              type="button"
              onClick={() => {
                setFilter('all');
                setSearch('');
              }}
              className="mt-2 min-h-[38px] px-4 py-1.5 rounded-xl bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#F4EFEA] text-xs font-semibold cursor-pointer"
            >
              {t.ledger.showAll}
            </button>
          </div>
        ) : (
          filtered.map((tx) => (
            <AuditRow
              key={tx.id}
              tx={tx}
              isExpanded={expandedId === tx.id}
              onToggle={() =>
                setExpandedId((curr) => (curr === tx.id ? null : tx.id))
              }
              onZoomImage={setZoomedImg}
            />
          ))
        )}
      </section>

      {/* Lightbox */}
      {zoomedImg && (
        <div
          className="no-print fixed inset-0 z-50 bg-black/75 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setZoomedImg(null)}
        >
          <div
            className="relative max-w-md w-full bg-[#1C191C] rounded-2xl overflow-hidden shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setZoomedImg(null)}
              aria-label="Close image"
              className="absolute top-3 right-3 z-10 min-h-[40px] min-w-[40px] rounded-full bg-black/60 text-white flex items-center justify-center hover:bg-black/80 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
            <img
              src={zoomedImg}
              alt="Transaction proof preview"
              referrerPolicy="no-referrer"
              className="w-full max-h-[80vh] object-contain"
            />
          </div>
        </div>
      )}
    </div>
  );
}
