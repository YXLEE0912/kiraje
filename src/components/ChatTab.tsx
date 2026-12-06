import React, { useEffect, useRef, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
  ImagePlus,
  Loader2,
  MessageSquareText,
  Minus,
  Plus,
  Receipt,
  Send,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';
import {
  formatMathFormula,
  NON_ADVISORY_DISCLAIMER,
} from '../services/api.js';
import {
  CsvBatchDraft,
  ExpenseCategory,
  OrderDraft,
  OrderLineItem,
  PaymentStatus,
  ReceiptDraft,
} from '../types/finance';

// 1. Editable Single Order Confirmation Card (Deterministic Trust Layer)
function OrderConfirmationCard({
  messageId,
  draft,
}: {
  messageId: string;
  draft: OrderDraft;
}) {
  const { saveOrderDraft, cancelChatDraft, setActiveTab, isMutating, skuMargins, t } =
    useSuaraKira();

  const [customer, setCustomer] = useState(draft.customer ?? '');
  const [pickupSlot, setPickupSlot] = useState(
    draft.pickupSlot ?? 'Friday 12PM–3PM'
  );
  const [items, setItems] = useState<OrderLineItem[]>(draft.items || []);
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus>(
    draft.paymentStatus
  );
  const [paidAmount, setPaidAmount] = useState(draft.paidAmount);
  const [alreadyFulfilled, setAlreadyFulfilled] = useState(
    draft.fulfillmentStatus === 'completed'
  );

  const computedTotal = Number(
    items
      .reduce((sum, it) => sum + Number(it.quantity) * Number(it.unitPrice), 0)
      .toFixed(2)
  );

  const effectivePaid =
    paymentStatus === 'paid'
      ? computedTotal
      : paymentStatus === 'unpaid'
      ? 0
      : Math.min(computedTotal, Math.max(0, paidAmount));
  const balanceDue = Math.max(
    0,
    Number((computedTotal - effectivePaid).toFixed(2))
  );

  const handleStatusChange = (status: PaymentStatus) => {
    setPaymentStatus(status);
    if (status === 'paid') setPaidAmount(computedTotal);
    else if (status === 'unpaid') setPaidAmount(0);
    else setPaidAmount(Number((computedTotal * 0.5).toFixed(2)));
  };

  const updateItemQty = (idx: number, delta: number) => {
    setItems((prev) =>
      prev.map((it, i) =>
        i === idx ? { ...it, quantity: Math.max(1, it.quantity + delta) } : it
      )
    );
  };

  const updateItemPrice = (idx: number, nextPrice: number) => {
    setItems((prev) =>
      prev.map((it, i) =>
        i === idx ? { ...it, unitPrice: Math.max(0, nextPrice) } : it
      )
    );
  };

  const updateItemSku = (idx: number, skuId: string) => {
    const chosen = skuMargins.find((m) => m.skuId === skuId);
    if (!chosen) return;
    setItems((prev) =>
      prev.map((it, i) =>
        i === idx
          ? { ...it, skuId: chosen.skuId, name: chosen.name, unitPrice: chosen.unitPrice }
          : it
      )
    );
  };

  if (draft.status === 'saved') {
    const total = draft.items.reduce((s, i) => s + i.quantity * i.unitPrice, 0);
    return (
      <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#2D6A4F]/40 dark:border-[#40916C]/40 p-4 space-y-2 max-w-lg w-full">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#2D6A4F] dark:text-[#40916C]">
            <CheckCircle2 className="w-4 h-4" />
            <span>{t.chat.savedBadge}</span>
          </span>
          <button
            type="button"
            onClick={() => setActiveTab('ledger')}
            className="text-xs font-semibold text-[#722F37] dark:text-[#E2B485] hover:underline cursor-pointer"
          >
            {t.chat.viewCashBook} →
          </button>
        </div>
        <p className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
          {draft.customer} · {draft.pickupSlot}
        </p>
        <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] font-mono tabular-nums">
          Total RM {total.toFixed(2)} · Paid RM {draft.paidAmount.toFixed(2)}
        </p>
      </div>
    );
  }

  if (draft.status === 'cancelled') {
    return (
      <div className="bg-[#FAF8F6] dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] px-4 py-3 text-xs text-[#6B5E62] dark:text-[#A89CA0] max-w-lg">
        Order draft for <strong>{draft.customer}</strong> discarded.
      </div>
    );
  }

  return (
    <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] overflow-hidden max-w-lg w-full shadow-xs">
      {/* Header */}
      <div className="px-4 py-3 bg-[#FAF8F6] dark:bg-[#121113]/60 border-b border-[#E7E2DD] dark:border-[#2E282C] flex items-center justify-between gap-2 flex-wrap">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
          <ShieldCheck className="w-4 h-4 text-[#2D6A4F] dark:text-[#40916C]" />
          <span>{t.chat.trustHeader}</span>
        </span>
        {draft.detectedCue && (
          <span className="text-[11px] font-semibold text-[#B45309] dark:text-[#E08E45]">
            {draft.detectedCue}
          </span>
        )}
      </div>

      <div className="p-4 space-y-4 text-sm">
        {/* Customer & Pickup Slot */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className="block space-y-1">
            <span className="text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
              {t.chat.customer}
            </span>
            <input
              type="text"
              value={customer}
              onChange={(e) => setCustomer(e.target.value)}
              className="w-full min-h-[40px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-sm font-medium focus:outline-none focus:ring-2 focus:ring-[#722F37] dark:focus:ring-[#A63A48]"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
              {t.chat.pickupSlot}
            </span>
            <select
              value={pickupSlot}
              onChange={(e) => setPickupSlot(e.target.value)}
              className="w-full min-h-[40px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-sm font-medium focus:outline-none focus:ring-2 focus:ring-[#722F37] dark:focus:ring-[#A63A48]"
            >
              <option value="Friday 12PM–3PM">Friday 12PM–3PM</option>
              <option value="Friday 3PM–6PM">Friday 3PM–6PM</option>
              <option value="Saturday 10AM–1PM">Saturday 10AM–1PM</option>
            </select>
          </label>
        </div>

        {/* Editable Line Items with +/- Quantity Steppers & Editable Unit Prices */}
        <div className="rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] divide-y divide-[#E7E2DD] dark:divide-[#2E282C] bg-[#FAF8F6]/60 dark:bg-[#121113]/50">
          {items.map((item, idx) => (
            <div
              key={`${item.skuId}-${idx}`}
              className="p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
            >
              <select
                value={item.skuId || ''}
                aria-label={`Product for ${item.name}`}
                onChange={(e) => updateItemSku(idx, e.target.value)}
                className="flex-1 min-h-[36px] px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-xs sm:text-sm font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] min-w-0"
              >
                <option value="">- Unassigned ({item.name}) -</option>
                <optgroup label="Butter Biscoff">
                  {skuMargins.filter((c) => c.baseName === 'Butter Biscoff').map((c) => (
                    <option key={c.skuId} value={c.skuId}>{c.name}</option>
                  ))}
                </optgroup>
                <optgroup label="Chocolate Chip">
                  {skuMargins.filter((c) => c.baseName === 'Chocolate Chip').map((c) => (
                    <option key={c.skuId} value={c.skuId}>{c.name}</option>
                  ))}
                </optgroup>
                <optgroup label="M&M Chocolate Chip">
                  {skuMargins.filter((c) => c.baseName === 'M&M Chocolate Chip').map((c) => (
                    <option key={c.skuId} value={c.skuId}>{c.name}</option>
                  ))}
                </optgroup>
                <optgroup label="Vanilla Chip">
                  {skuMargins.filter((c) => c.baseName === 'Vanilla Chip').map((c) => (
                    <option key={c.skuId} value={c.skuId}>{c.name}</option>
                  ))}
                </optgroup>
                <optgroup label="Soft Cookies">
                  {skuMargins.filter((c) => c.group === 'soft').map((c) => (
                    <option key={c.skuId} value={c.skuId}>{c.name}</option>
                  ))}
                </optgroup>
              </select>

              <div className="flex items-center gap-2 shrink-0">
                {/* +/- Stepper */}
                <div className="inline-flex items-center rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C]">
                  <button
                    type="button"
                    onClick={() => updateItemQty(idx, -1)}
                    aria-label={`Decrease ${item.name}`}
                    className="w-8 h-8 flex items-center justify-center text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-white cursor-pointer"
                  >
                    <Minus className="w-3.5 h-3.5" />
                  </button>
                  <span className="w-7 text-center font-mono tabular-nums text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                    {item.quantity}
                  </span>
                  <button
                    type="button"
                    onClick={() => updateItemQty(idx, 1)}
                    aria-label={`Increase ${item.name}`}
                    className="w-8 h-8 flex items-center justify-center text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-white cursor-pointer"
                  >
                    <Plus className="w-3.5 h-3.5" />
                  </button>
                </div>

                <span className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">× RM</span>
                <input
                  type="number"
                  min={0}
                  step="0.50"
                  value={item.unitPrice}
                  aria-label={`Unit price for ${item.name}`}
                  onChange={(e) =>
                    updateItemPrice(idx, Number(e.target.value) || 0)
                  }
                  className="w-18 px-2 py-1 min-h-[32px] rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-right font-mono tabular-nums text-xs font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] focus:outline-none focus:ring-2 focus:ring-[#722F37]"
                />
              </div>
            </div>
          ))}
        </div>

        {/* Deterministic Math Verification Line */}
        <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-[#2D6A4F]/10 dark:bg-[#40916C]/15 text-[#2D6A4F] dark:text-[#40916C] text-xs font-mono tabular-nums font-semibold">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span className="leading-snug">{formatMathFormula(items)}</span>
        </div>

        {/* Payment Status Selector */}
        <div className="space-y-1.5">
          <span className="text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0] block">
            {t.chat.paymentStatus}
          </span>
          <div className="grid grid-cols-3 gap-1.5 p-1 rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C]">
            {(
              [
                { key: 'paid', label: t.chat.paid },
                { key: 'partial', label: t.chat.partial },
                { key: 'unpaid', label: t.chat.unpaid },
              ] as const
            ).map((opt) => {
              const active = paymentStatus === opt.key;
              return (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => handleStatusChange(opt.key)}
                  className={`min-h-[38px] rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                    active
                      ? opt.key === 'paid'
                        ? 'bg-[#2D6A4F] dark:bg-[#40916C] text-white'
                        : 'bg-[#B45309] dark:bg-[#E08E45] text-white'
                      : 'text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        {paymentStatus === 'partial' && (
          <div className="rounded-xl p-3 bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C] space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#1F1A1C] dark:text-[#F4EFEA]">
                {t.chat.amountPaid}
              </span>
              <span className="font-mono tabular-nums font-bold text-[#B45309] dark:text-[#E08E45]">
                {t.chat.balanceDue}: RM {balanceDue.toFixed(2)}
              </span>
            </div>
            <input
              type="number"
              min={0}
              max={computedTotal}
              step="0.50"
              value={paidAmount}
              onChange={(e) =>
                setPaidAmount(Math.max(0, Number(e.target.value) || 0))
              }
              className="w-full min-h-[38px] px-3 py-1.5 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]"
            />
          </div>
        )}

        {/* Walk-in: already fulfilled at save time (stock deducted immediately) */}
        <label className="flex items-center gap-2 px-3 py-2 rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C] text-xs font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] cursor-pointer">
          <input
            type="checkbox"
            checked={alreadyFulfilled}
            onChange={(e) => setAlreadyFulfilled(e.target.checked)}
            className="w-4 h-4 accent-[#722F37] cursor-pointer"
          />
          <span>{t.chat.alreadyFulfilled}</span>
        </label>

        {/* Save / Cancel */}
        <div className="flex items-center gap-2 pt-1">
          <button
            type="button"
            disabled={isMutating}
            onClick={() =>
              void saveOrderDraft(messageId, {
                ...draft,
                customer,
                pickupSlot,
                items: items.map((it) => ({
                  ...it,
                  lineTotal: Number((it.quantity * it.unitPrice).toFixed(2)),
                })),
                total: computedTotal,
                paymentStatus,
                paidAmount: effectivePaid,
                fulfillmentStatus: alreadyFulfilled ? 'completed' : 'pending',
              })
            }
            className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] disabled:opacity-60 text-white text-xs sm:text-sm font-semibold transition-colors cursor-pointer"
          >
            {t.chat.saveRecord}
          </button>
          <button
            type="button"
            onClick={() => cancelChatDraft(messageId)}
            className="min-h-[44px] px-4 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA] text-xs sm:text-sm font-semibold cursor-pointer"
          >
            {t.chat.cancel}
          </button>
        </div>
      </div>
    </div>
  );
}

// 2. Editable Batch CSV Import Confirmation Card
function CsvBatchConfirmationCard({
  messageId,
  draft,
}: {
  messageId: string;
  draft: CsvBatchDraft;
}) {
  const { saveCsvBatchDraft, cancelChatDraft, setActiveTab, isMutating, skuMargins, t } =
    useSuaraKira();
  const [rows, setRows] = useState(draft.rows);

  const updateRowSku = (rowIdx: number, itemIdx: number, skuId: string) => {
    const chosen = skuMargins.find((m) => m.skuId === skuId);
    if (!chosen) return;
    setRows((prev) =>
      prev.map((r, i) =>
        i === rowIdx
          ? {
              ...r,
              items: r.items.map((it, j) =>
                j === itemIdx
                  ? { ...it, skuId: chosen.skuId, name: chosen.name, unitPrice: chosen.unitPrice }
                  : it
              ),
            }
          : r
      )
    );
  };

  const updateRowQty = (rowIdx: number, itemIdx: number, nextQty: number) => {
    setRows((prev) =>
      prev.map((r, i) =>
        i === rowIdx
          ? {
              ...r,
              items: r.items.map((it, j) =>
                j === itemIdx ? { ...it, quantity: Math.max(1, nextQty) } : it
              ),
            }
          : r
      )
    );
  };

  const updateRowPrice = (rowIdx: number, itemIdx: number, nextPrice: number) => {
    setRows((prev) =>
      prev.map((r, i) =>
        i === rowIdx
          ? {
              ...r,
              items: r.items.map((it, j) =>
                j === itemIdx ? { ...it, unitPrice: Math.max(0, nextPrice) } : it
              ),
            }
          : r
      )
    );
  };

  const removeRowItem = (rowIdx: number, itemIdx: number) => {
    setRows((prev) =>
      prev.map((r, i) =>
        i === rowIdx ? { ...r, items: r.items.filter((_, j) => j !== itemIdx) } : r
      )
    );
  };

  const addRowItem = (rowIdx: number) => {
    setRows((prev) =>
      prev.map((r, i) =>
        i === rowIdx
          ? {
              ...r,
              items: [
                ...r.items,
                { skuId: '', name: 'New item', quantity: 1, unitPrice: 0, lineTotal: 0 },
              ],
            }
          : r
      )
    );
  };

  if (draft.status === 'saved') {
    const count = draft.rows.filter((r) => r.included).length;
    return (
      <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#2D6A4F]/40 dark:border-[#40916C]/40 p-4 space-y-2 max-w-xl w-full">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#2D6A4F] dark:text-[#40916C]">
            <CheckCircle2 className="w-4 h-4" />
            <span>
              Imported {count} orders from {draft.fileName}
            </span>
          </span>
          <button
            type="button"
            onClick={() => setActiveTab('ledger')}
            className="text-xs font-semibold text-[#722F37] dark:text-[#E2B485] hover:underline cursor-pointer"
          >
            {t.chat.viewCashBook} →
          </button>
        </div>
      </div>
    );
  }

  if (draft.status === 'cancelled') {
    return (
      <div className="bg-[#FAF8F6] dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] px-4 py-3 text-xs text-[#6B5E62] dark:text-[#A89CA0] max-w-xl">
        CSV import batch ({draft.fileName}) discarded.
      </div>
    );
  }

  const selectedCount = rows.filter((r) => r.included).length;
  const batchTotal = rows
    .filter((r) => r.included)
    .reduce(
      (sum, r) =>
        sum + r.items.reduce((s, it) => s + it.quantity * it.unitPrice, 0),
      0
    );

  return (
    <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] overflow-hidden max-w-xl w-full shadow-xs">
      <div className="px-4 py-3 bg-[#FAF8F6] dark:bg-[#121113]/60 border-b border-[#E7E2DD] dark:border-[#2E282C] flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
          <FileSpreadsheet className="w-4 h-4 text-[#722F37] dark:text-[#E2B485]" />
          <span>CSV Batch Verification · {draft.fileName}</span>
        </span>
        <span className="font-mono tabular-nums text-xs font-bold text-[#2D6A4F] dark:text-[#40916C]">
          RM {batchTotal.toFixed(2)} ✓
        </span>
      </div>

      <div className="p-4 space-y-3">
        <div className="space-y-2.5">
          {rows.map((row, idx) => {
            const rowTotal = row.items.reduce(
              (s, it) => s + it.quantity * it.unitPrice,
              0
            );
            return (
              <div
                key={row.id}
                className={`rounded-xl border p-3 space-y-2 transition-opacity ${
                  row.included
                    ? 'border-[#E7E2DD] dark:border-[#2E282C] bg-[#FAF8F6]/70 dark:bg-[#121113]/60'
                    : 'border-dashed border-[#E7E2DD] dark:border-[#2E282C] opacity-50'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={row.included}
                      onChange={(e) =>
                        setRows((prev) =>
                          prev.map((r, i) =>
                            i === idx
                              ? { ...r, included: e.target.checked }
                              : r
                          )
                        )
                      }
                      className="rounded accent-[#722F37]"
                    />
                    <span className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                      {row.customer}
                    </span>
                    <span className="text-xs text-[#6B5E62] dark:text-[#A89CA0]">
                      · {row.pickupSlot}
                    </span>
                  </label>

                  <select
                    value={row.paymentStatus}
                    onChange={(e) => {
                      const next = e.target.value as PaymentStatus;
                      setRows((prev) =>
                        prev.map((r, i) =>
                          i === idx
                            ? {
                                ...r,
                                paymentStatus: next,
                                paidAmount: next === 'paid' ? rowTotal : 0,
                              }
                            : r
                        )
                      );
                    }}
                    className="text-xs font-semibold px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#1F1A1C] dark:text-[#F4EFEA]"
                  >
                    <option value="paid">Paid</option>
                    <option value="unpaid">Unpaid</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  {row.items.map((it, itemIdx) => (
                    <div key={itemIdx} className="space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <select
                          value={it.skuId || ''}
                          aria-label={`Product for ${it.name} in row ${idx + 1}`}
                          onChange={(e) => updateRowSku(idx, itemIdx, e.target.value)}
                          className="flex-1 min-h-[30px] px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-xs font-medium text-[#1F1A1C] dark:text-[#F4EFEA] min-w-0"
                        >
                          <option value="">- Unassigned ({it.name}) -</option>
                          <optgroup label="Butter Biscoff">
                            {skuMargins.filter((c) => c.baseName === 'Butter Biscoff').map((c) => (
                              <option key={c.skuId} value={c.skuId}>{c.name}</option>
                            ))}
                          </optgroup>
                          <optgroup label="Chocolate Chip">
                            {skuMargins.filter((c) => c.baseName === 'Chocolate Chip').map((c) => (
                              <option key={c.skuId} value={c.skuId}>{c.name}</option>
                            ))}
                          </optgroup>
                          <optgroup label="M&M Chocolate Chip">
                            {skuMargins.filter((c) => c.baseName === 'M&M Chocolate Chip').map((c) => (
                              <option key={c.skuId} value={c.skuId}>{c.name}</option>
                            ))}
                          </optgroup>
                          <optgroup label="Vanilla Chip">
                            {skuMargins.filter((c) => c.baseName === 'Vanilla Chip').map((c) => (
                              <option key={c.skuId} value={c.skuId}>{c.name}</option>
                            ))}
                          </optgroup>
                          <optgroup label="Soft Cookies">
                            {skuMargins.filter((c) => c.group === 'soft').map((c) => (
                              <option key={c.skuId} value={c.skuId}>{c.name}</option>
                            ))}
                          </optgroup>
                        </select>
                        {row.items.length > 1 && (
                          <button
                            type="button"
                            disabled={isMutating}
                            aria-label={`Remove ${it.name} from row ${idx + 1}`}
                            onClick={() => removeRowItem(idx, itemIdx)}
                            className="min-h-[28px] px-2 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#722F37] dark:text-[#E2B485] hover:bg-[#F3E8EA] dark:hover:bg-[#2D1B20] cursor-pointer"
                          >
                            X
                          </button>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          min={1}
                          step="1"
                          value={it.quantity}
                          aria-label={`Quantity for ${it.name}`}
                          onChange={(e) => updateRowQty(idx, itemIdx, Math.floor(Number(e.target.value) || 1))}
                          className="w-14 text-center px-1 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-[#1F1A1C] dark:text-[#F4EFEA]"
                        />
                        <span className="text-[#6B5E62] dark:text-[#A89CA0]">x RM</span>
                        <input
                          type="number"
                          min={0}
                          step="0.50"
                          value={it.unitPrice}
                          aria-label={`Unit price for ${it.name}`}
                          onChange={(e) => updateRowPrice(idx, itemIdx, Number(e.target.value) || 0)}
                          className="w-16 text-right px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-[#1F1A1C] dark:text-[#F4EFEA]"
                        />
                      </div>
                    </div>
                  ))}
                  <button
                    type="button"
                    disabled={isMutating}
                    aria-label={`Add item to row ${idx + 1}`}
                    onClick={() => addRowItem(idx)}
                    className="inline-flex items-center gap-1 min-h-[28px] px-2.5 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#722F37] dark:text-[#E2B485] hover:bg-[#F3E8EA] dark:hover:bg-[#2D1B20] text-xs font-semibold cursor-pointer disabled:opacity-60"
                  >
                    + Add item
                  </button>
                </div>
                <p className="text-[11px] font-mono tabular-nums text-[#2D6A4F] dark:text-[#40916C] font-semibold">
                  {formatMathFormula(row.items)}
                </p>
              </div>
            );
          })}
        </div>

        <div className="flex items-center gap-2 pt-1">
          <button
            type="button"
            disabled={selectedCount === 0 || isMutating}
            onClick={() => void saveCsvBatchDraft(messageId, rows)}
            className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] disabled:opacity-50 text-white text-xs sm:text-sm font-semibold transition-colors cursor-pointer"
          >
            {t.chat.saveBatch} ({selectedCount})
          </button>
          <button
            type="button"
            onClick={() => cancelChatDraft(messageId)}
            className="min-h-[44px] px-4 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#6B5E62] dark:text-[#A89CA0] text-xs sm:text-sm font-semibold cursor-pointer"
          >
            {t.chat.cancel}
          </button>
        </div>
      </div>
    </div>
  );
}

// 3. Editable Inventory Cost Receipt Confirmation Card
function ReceiptConfirmationCard({
  messageId,
  draft,
}: {
  messageId: string;
  draft: ReceiptDraft;
}) {
  const { saveReceiptDraft, cancelChatDraft, setActiveTab, isMutating, stockItems, skuMargins, t } =
    useSuaraKira();
  const [storeName, setStoreName] = useState(draft.storeName);
  const [date, setDate] = useState(draft.date);
  const [category, setCategory] = useState<ExpenseCategory>(
    draft.category === 'Ingredients' || draft.category === 'Inventory Cost'
      ? 'Inventory'
      : draft.category || 'Inventory'
  );
  const [lineItems, setLineItems] = useState(draft.lineItems || []);

  const computedTotal = Number(
    lineItems.reduce((s, li) => s + Number(li.amount || 0), 0).toFixed(2)
  );

  if (draft.status === 'saved') {
    const total = draft.lineItems.reduce((s, li) => s + li.amount, 0);
    return (
      <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#2D6A4F]/40 dark:border-[#40916C]/40 p-4 space-y-2 max-w-lg w-full">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#2D6A4F] dark:text-[#40916C]">
            <CheckCircle2 className="w-4 h-4" />
            <span>
              {t.chat.savedBadge} ({draft.receiptId})
            </span>
          </span>
          <button
            type="button"
            onClick={() => setActiveTab('ledger')}
            className="text-xs font-semibold text-[#722F37] dark:text-[#E2B485] hover:underline cursor-pointer"
          >
            {t.chat.viewCashBook} →
          </button>
        </div>
        <p className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
          {draft.storeName} · {t.categories[draft.category] || draft.category}
        </p>
        <p className="text-xs font-mono tabular-nums font-bold text-[#722F37] dark:text-[#A63A48]">
          −RM {total.toFixed(2)}
        </p>
      </div>
    );
  }

  if (draft.status === 'cancelled') {
    return (
      <div className="bg-[#FAF8F6] dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] px-4 py-3 text-xs text-[#6B5E62] dark:text-[#A89CA0] max-w-lg">
        Receipt draft {draft.receiptId} discarded.
      </div>
    );
  }

  return (
    <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] overflow-hidden max-w-lg w-full shadow-xs">
      <div className="px-4 py-3 bg-[#FAF8F6] dark:bg-[#121113]/60 border-b border-[#E7E2DD] dark:border-[#2E282C] flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
          <Receipt className="w-4 h-4 text-[#722F37] dark:text-[#E2B485]" />
          <span>{t.chat.receiptCardHeader} · {draft.receiptId}</span>
        </span>
        <span className="text-xs font-mono font-bold text-[#2D6A4F] dark:text-[#40916C]">
          RM {computedTotal.toFixed(2)} ✓
        </span>
      </div>

      <div className="p-4 space-y-3.5 text-sm">
        <label className="block space-y-1">
          <span className="text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
            {t.chat.supplier}
          </span>
          <input
            type="text"
            value={storeName}
            onChange={(e) => setStoreName(e.target.value)}
            className="w-full min-h-[40px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-sm font-medium focus:outline-none focus:ring-2 focus:ring-[#722F37]"
          />
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="block space-y-1">
            <span className="text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
              {t.chat.date}
            </span>
            <input
              type="text"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className="w-full min-h-[40px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-xs sm:text-sm font-medium"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
              {t.chat.category}
            </span>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value as ExpenseCategory)}
              className="w-full min-h-[40px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-xs sm:text-sm font-medium"
            >
              <option value="Inventory">{t.categories.Inventory}</option>
              <option value="Packaging">{t.categories.Packaging}</option>
              <option value="Utilities">{t.categories.Utilities}</option>
            </select>
          </label>
        </div>

        <div className="rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] divide-y divide-[#E7E2DD] dark:border-[#2E282C] bg-[#FAF8F6]/60 dark:bg-[#121113]/50">
          {lineItems.map((li, idx) => (
            <div key={idx} className="px-3 py-2 space-y-1.5 text-xs">
              {/* Stock-item assignment dropdown - fix parser mis-matches before saving */}
              <div className="flex items-center justify-between gap-2">
                <select
                  value={li.stockItemId || ''}
                  aria-label={`Stock item for ${li.name}`}
                  onChange={(e) => {
                    const chosen = skuMargins.find(
                      (c) => c.skuId === e.target.value
                    );
                    setLineItems((prev) =>
                      prev.map((row, i) =>
                        i === idx
                          ? {
                              ...row,
                              stockItemId: chosen?.skuId ?? null,
                              name: chosen?.name ?? row.name,
                            }
                          : row
                      )
                    );
                  }}
                  className="flex-1 min-h-[34px] px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#1F1A1C] dark:text-[#F4EFEA] font-medium"
                >
                  <option value="">- Unassigned ({li.name}) -</option>
                  <optgroup label="Butter Biscoff">
                    {skuMargins.filter((c) => c.baseName === 'Butter Biscoff').map((c) => (
                      <option key={c.skuId} value={c.skuId}>
                        {c.name} (cost RM {c.estimatedCost.toFixed(2)})
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Chocolate Chip">
                    {skuMargins.filter((c) => c.baseName === 'Chocolate Chip').map((c) => (
                      <option key={c.skuId} value={c.skuId}>
                        {c.name} (cost RM {c.estimatedCost.toFixed(2)})
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="M&M Chocolate Chip">
                    {skuMargins.filter((c) => c.baseName === 'M&M Chocolate Chip').map((c) => (
                      <option key={c.skuId} value={c.skuId}>
                        {c.name} (cost RM {c.estimatedCost.toFixed(2)})
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Vanilla Chip">
                    {skuMargins.filter((c) => c.baseName === 'Vanilla Chip').map((c) => (
                      <option key={c.skuId} value={c.skuId}>
                        {c.name} (cost RM {c.estimatedCost.toFixed(2)})
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Soft Cookies">
                    {skuMargins.filter((c) => c.group === 'soft').map((c) => (
                      <option key={c.skuId} value={c.skuId}>
                        {c.name} (cost RM {c.estimatedCost.toFixed(2)})
                      </option>
                    ))}
                  </optgroup>
                </select>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    disabled={isMutating}
                    aria-label={`Remove ${li.name}`}
                    onClick={() => setLineItems((prev) => prev.filter((_, i) => i !== idx))}
                    className="min-h-[28px] px-2 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#722F37] dark:text-[#E2B485] hover:bg-[#F3E8EA] dark:hover:bg-[#2D1B20] cursor-pointer"
                  >
                    X
                  </button>
                </div>
              </div>
              <div className="flex items-end justify-between gap-2 text-[10px] font-semibold text-[#6B5E62] dark:text-[#A89CA0] uppercase tracking-wide">
                <div className="flex flex-col">
                  <span>Qty</span>
                </div>
                <div className="flex flex-col">
                  <span>Unit Cost (RM)</span>
                </div>
                <div className="flex flex-col">
                  <span className="w-20 text-right">Total (RM)</span>
                </div>
              </div>
              <div className="flex items-end justify-between gap-2">
                <div className="flex items-end gap-1.5 min-w-0">
                  {(li.quantity ?? 0) > 0 && (
                    <input
                      type="number"
                      min={1}
                      step="1"
                      value={li.quantity ?? 1}
                      aria-label={`Quantity for ${li.name}`}
                      onChange={(e) => {
                        const nextQty = Math.max(1, Math.floor(Number(e.target.value) || 1));
                        setLineItems((prev) =>
                          prev.map((row, i) => {
                            if (i !== idx) return row;
                            return {
                              ...row,
                              quantity: nextQty,
                              amount: Number(((row.unitPrice ?? 0) * nextQty).toFixed(2)) || row.amount,
                            };
                          })
                        );
                      }}
                      className="w-14 text-center px-1 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-[#1F1A1C] dark:text-[#F4EFEA]"
                    />
                  )}
                  <input
                      type="number"
                      min={0}
                      step="0.50"
                      value={li.unitPrice ?? 0}
                      aria-label={`Unit price for ${li.name}`}
                      onChange={(e) => {
                        const next = Math.max(0, Number(e.target.value) || 0);
                        setLineItems((prev) =>
                          prev.map((row, i) => {
                            if (i !== idx) return row;
                            const qty = row.quantity ?? 1;
                            return {
                              ...row,
                              unitPrice: next,
                              amount: Number((qty * next).toFixed(2)),
                            };
                          })
                        );
                      }}
                      className="w-16 text-right px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums text-[#1F1A1C] dark:text-[#F4EFEA]"
                    />
                </div>
                <input
                  type="number"
                  min={0}
                  step="0.50"
                  value={li.amount}
                  aria-label={`Amount for ${li.name}`}
                  onChange={(e) => {
                    const next = Math.max(0, Number(e.target.value) || 0);
                    setLineItems((prev) =>
                      prev.map((row, i) =>
                        i === idx ? { ...row, amount: next } : row
                      )
                    );
                  }}
                  className="w-20 text-right px-2 py-1 rounded-lg border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] font-mono tabular-nums font-semibold text-[#1F1A1C] dark:text-[#F4EFEA]"
                />
              </div>
            </div>
          ))}
          <div className="px-3 py-2.5 flex items-center justify-between bg-white dark:bg-[#1C191C] rounded-b-xl text-xs">
            <button
              type="button"
              disabled={isMutating}
              aria-label="Add a new line"
              onClick={() =>
                setLineItems((prev) => [
                  ...prev,
                  { name: '', amount: 0, stockItemId: null, quantity: 1, unitPrice: 0 },
                ])
              }
              className="inline-flex items-center gap-1.5 min-h-[32px] px-3 py-1.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#722F37] dark:text-[#E2B485] hover:bg-[#F3E8EA] dark:hover:bg-[#2D1B20] text-xs font-semibold cursor-pointer disabled:opacity-60"
            >
              + Add line
            </button>
            <span className="font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.chat.receiptTotal}
            </span>
            <span className="font-mono tabular-nums font-bold text-[#722F37] dark:text-[#A63A48]">
              RM {computedTotal.toFixed(2)}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 pt-1">
          <button
            type="button"
            disabled={isMutating}
            onClick={() =>
              void saveReceiptDraft(messageId, {
                ...draft,
                storeName,
                date,
                category,
                lineItems,
                total: computedTotal,
              })
            }
            className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] disabled:opacity-60 text-white text-xs sm:text-sm font-semibold transition-colors cursor-pointer"
          >
            {t.chat.saveExpense}
          </button>
          <button
            type="button"
            onClick={() => cancelChatDraft(messageId)}
            className="min-h-[44px] px-4 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-[#6B5E62] dark:text-[#A89CA0] text-xs sm:text-sm font-semibold cursor-pointer"
          >
            {t.chat.cancel}
          </button>
        </div>
      </div>
    </div>
  );
}

const STARTER_PROMPTS = [
  "What do I need to prep & restock for Friday's pickup?",
  'Which SKU gives me the highest profit margin?',
  "Who hasn't paid yet?",
  'What documents do I need for TEKUN / LHDN Form B?',
];

export function ChatTab() {
  const {
    t,
    chatMessages,
    isChatBusy,
    sendChatTextOrOrder,
    uploadWhatsAppScreenshot,
    importCsvFile,
    uploadReceiptPhoto,
  } = useSuaraKira();

  const [inputMode, setInputMode] = useState<'whatsapp' | 'csv' | 'receipt'>(
    'whatsapp'
  );
  const [textValue, setTextValue] = useState('');
  const [zoomedImg, setZoomedImg] = useState<string | null>(null);

  const feedEndRef = useRef<HTMLDivElement | null>(null);
  const screenshotInputRef = useRef<HTMLInputElement | null>(null);
  const csvInputRef = useRef<HTMLInputElement | null>(null);
  const receiptInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages.length, isChatBusy]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!textValue.trim() || isChatBusy) return;
    const msg = textValue;
    setTextValue('');
    void sendChatTextOrOrder(msg);
  };

  const handleScreenshotFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const caption = textValue.trim() || undefined;
    setTextValue('');
    void uploadWhatsAppScreenshot(file, caption);
    e.target.value = '';
  };

  const handleCsvFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    void importCsvFile(file);
    e.target.value = '';
  };

  const handleReceiptFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    void uploadReceiptPhoto(file, file.name);
    e.target.value = '';
  };

  return (
    <div className="flex flex-col h-[calc(100dvh-6rem)] lg:h-[calc(100dvh-3.5rem)]">
      {/* Header */}
      <div className="pb-4 border-b border-[#E7E2DD] dark:border-[#2E282C] shrink-0">
        <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#1F1A1C] dark:text-[#F4EFEA]">
          {t.chat.title}
        </h1>
        <p className="text-xs sm:text-sm text-[#6B5E62] dark:text-[#A89CA0] mt-0.5">
          {t.chat.subtitle}
        </p>
      </div>

      {/* Scrollable Conversation Stream */}
      <div className="flex-1 overflow-y-auto py-5 space-y-5 pr-1">
        {chatMessages.length === 0 && !isChatBusy && (
          <div className="my-8 mx-auto max-w-md text-center rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] p-6 space-y-2">
            <div className="w-10 h-10 rounded-xl bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#E2B485] flex items-center justify-center mx-auto">
              <MessageSquareText className="w-5 h-5" />
            </div>
            <p className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.chat.emptyTitle}
            </p>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] leading-relaxed">
              {t.chat.emptyBody}
            </p>
          </div>
        )}

        {chatMessages.map((msg) => {
          const isUser = msg.sender === 'user';
          return (
            <div
              key={msg.id}
              className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
            >
              {/* WhatsApp Screenshot Bubble */}
              {msg.kind === 'whatsapp_screenshot' && (
                <div className="max-w-xs sm:max-w-sm bg-[#722F37] dark:bg-[#A63A48] text-white rounded-2xl rounded-tr-xs p-2.5 space-y-2 shadow-xs">
                  {msg.imageUrl && (
                    <button
                      type="button"
                      onClick={() => setZoomedImg(msg.imageUrl!)}
                      className="block w-full overflow-hidden rounded-xl cursor-pointer"
                    >
                      <img
                        src={msg.imageUrl}
                        alt="Uploaded WhatsApp order screenshot"
                        referrerPolicy="no-referrer"
                        className="w-full h-44 object-cover hover:scale-[1.02] transition-transform"
                      />
                    </button>
                  )}
                  <div className="px-1 space-y-0.5">
                    <p className="text-[11px] font-semibold text-[#F3E8EA]/80">
                      {msg.caption}
                    </p>
                    {msg.text && (
                      <p className="text-xs leading-relaxed text-white">
                        &ldquo;{msg.text}&rdquo;
                      </p>
                    )}
                  </div>
                </div>
              )}

              {/* Receipt Photo Bubble */}
              {msg.kind === 'receipt_photo' && (
                <div className="max-w-xs bg-[#722F37] dark:bg-[#A63A48] text-white rounded-2xl rounded-tr-xs p-2.5 space-y-2 shadow-xs">
                  {msg.imageUrl && (
                    <button
                      type="button"
                      onClick={() => setZoomedImg(msg.imageUrl!)}
                      className="block w-full overflow-hidden rounded-xl cursor-pointer"
                    >
                      <img
                        src={msg.imageUrl}
                        alt={msg.caption || t.chat.modeReceipt}
                        referrerPolicy="no-referrer"
                        className="w-full h-44 object-cover hover:scale-[1.02] transition-transform"
                      />
                    </button>
                  )}
                  <p className="text-xs font-semibold px-1 text-[#F4EFEA]">
                    {msg.caption}
                  </p>
                </div>
              )}

              {/* CSV Upload Bubble */}
              {msg.kind === 'csv_upload' && (
                <div className="max-w-sm bg-[#722F37] dark:bg-[#A63A48] text-white rounded-2xl rounded-tr-xs px-4 py-3 space-y-1 shadow-xs">
                  <div className="flex items-center gap-2 text-xs font-bold">
                    <FileSpreadsheet className="w-4 h-4 text-[#E2B485]" />
                    <span>{msg.caption}</span>
                  </div>
                  <p className="text-xs text-[#F3E8EA]/90">{msg.text}</p>
                </div>
              )}

              {/* Text / Grounded Q&A Bubble */}
              {msg.kind === 'text' && (
                <div
                  className={`max-w-[90%] sm:max-w-xl rounded-2xl px-4 py-3.5 text-sm leading-relaxed whitespace-pre-line ${
                    isUser
                      ? 'bg-[#722F37] dark:bg-[#A63A48] text-white rounded-tr-xs'
                      : 'bg-white dark:bg-[#1C191C] border border-[#E7E2DD] dark:border-[#2E282C] text-[#1F1A1C] dark:text-[#F4EFEA] rounded-tl-xs space-y-3'
                  }`}
                >
                  <div>{msg.text}</div>

                  {msg.citations && msg.citations.length > 0 && (
                    <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-[#E7E2DD] dark:border-[#2E282C]">
                      {msg.citations.map((c) => (
                        <a
                          key={c.label}
                          href={c.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-semibold text-[#722F37] dark:text-[#E2B485] hover:underline"
                        >
                          <span>{c.label}</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      ))}
                    </div>
                  )}

                  {msg.includeDisclaimer && (
                    <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] pt-2 border-t border-[#E7E2DD] dark:border-[#2E282C] italic">
                      {NON_ADVISORY_DISCLAIMER}
                    </p>
                  )}
                </div>
              )}

              {/* Confirmation Cards */}
              {msg.kind === 'order_card' && msg.orderDraft && (
                <OrderConfirmationCard
                  messageId={msg.id}
                  draft={msg.orderDraft}
                />
              )}
              {msg.kind === 'csv_batch_card' && msg.csvBatchDraft && (
                <CsvBatchConfirmationCard
                  messageId={msg.id}
                  draft={msg.csvBatchDraft}
                />
              )}
              {msg.kind === 'receipt_card' && msg.receiptDraft && (
                <ReceiptConfirmationCard
                  messageId={msg.id}
                  draft={msg.receiptDraft}
                />
              )}

              <span className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] mt-1 px-1 tabular-nums">
                {isUser ? 'You' : 'KiraJe'} · {msg.timestamp}
              </span>
            </div>
          );
        })}
        {isChatBusy && (
          <div className="flex items-start">
            <div className="inline-flex items-center gap-2 rounded-2xl rounded-tl-xs px-4 py-3 bg-white dark:bg-[#1C191C] border border-[#E7E2DD] dark:border-[#2E282C] text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
              <Loader2 className="w-4 h-4 animate-spin text-[#722F37] dark:text-[#E2B485]" />
              <span>{t.common.processing}</span>
            </div>
          </div>
        )}

        <div ref={feedEndRef} />
      </div>

      {/* Unified Multimodal Composer (NO Voice / NO Mic UI!) */}
      <div className="shrink-0 pt-3 border-t border-[#E7E2DD] dark:border-[#2E282C] space-y-2.5 bg-[#FAF8F6] dark:bg-[#121113]">
        {/* Grounded Business Q&A Starter Prompts */}
        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
          {STARTER_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={isChatBusy}
              onClick={() => void sendChatTextOrOrder(prompt)}
              className="px-3 py-1.5 min-h-[36px] rounded-xl bg-white dark:bg-[#1C191C] border border-[#E7E2DD] dark:border-[#2E282C] hover:border-[#722F37]/50 dark:hover:border-[#A63A48] disabled:opacity-50 text-xs font-medium text-[#1F1A1C] dark:text-[#F4EFEA] whitespace-nowrap shrink-0 transition-colors cursor-pointer"
            >
              {prompt}
            </button>
          ))}
        </div>

        {/* 3-Mode Selector + Input Box */}
        <div className="bg-white dark:bg-[#1C191C] border border-[#E7E2DD] dark:border-[#2E282C] rounded-2xl p-2 space-y-2 shadow-xs">
          {/* Mode Tabs */}
          <div className="flex items-center justify-between gap-2 flex-wrap px-1">
            <div className="inline-flex items-center gap-1 p-0.5 rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C]">
              {(
                [
                  {
                    key: 'whatsapp',
                    label: t.chat.modeWhatsapp,
                    icon: ImagePlus,
                  },
                  {
                    key: 'csv',
                    label: t.chat.modeCsv,
                    icon: FileSpreadsheet,
                  },
                  {
                    key: 'receipt',
                    label: t.chat.modeReceipt,
                    icon: Camera,
                  },
                ] as const
              ).map((m) => {
                const Icon = m.icon;
                const active = inputMode === m.key;
                return (
                  <button
                    key={m.key}
                    type="button"
                    onClick={() => setInputMode(m.key)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 min-h-[34px] rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer ${
                      active
                        ? 'bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#F4EFEA]'
                        : 'text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span>{m.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Contextual Quick Actions for Active Mode */}
            <div className="flex items-center gap-1.5">
              {inputMode === 'whatsapp' && (
                <button
                  type="button"
                  disabled={isChatBusy}
                  onClick={() => screenshotInputRef.current?.click()}
                  className="px-3 py-1.5 min-h-[34px] rounded-lg bg-[#F3E8EA] dark:bg-[#2D1B20] text-xs font-semibold text-[#722F37] dark:text-[#E2B485] hover:opacity-90 disabled:opacity-50 cursor-pointer whitespace-nowrap"
                >
                  {t.chat.uploadScreenshot}
                </button>
              )}

              {inputMode === 'csv' && (
                <button
                  type="button"
                  disabled={isChatBusy}
                  onClick={() => csvInputRef.current?.click()}
                  className="px-3 py-1.5 min-h-[34px] rounded-lg bg-[#722F37] dark:bg-[#A63A48] text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50 cursor-pointer whitespace-nowrap"
                >
                  {t.chat.uploadCsv}
                </button>
              )}

              {inputMode === 'receipt' && (
                <button
                  type="button"
                  disabled={isChatBusy}
                  onClick={() => receiptInputRef.current?.click()}
                  className="px-3 py-1.5 min-h-[34px] rounded-lg bg-[#722F37] dark:bg-[#A63A48] text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50 cursor-pointer whitespace-nowrap"
                >
                  {t.chat.uploadReceipt}
                </button>
              )}
            </div>
          </div>

          {/* Hidden File Inputs */}
          <input
            ref={screenshotInputRef}
            type="file"
            accept="image/*"
            onChange={handleScreenshotFile}
            className="hidden"
          />
          <input
            ref={csvInputRef}
            type="file"
            accept=".csv,text/csv"
            onChange={handleCsvFile}
            className="hidden"
          />
          <input
            ref={receiptInputRef}
            type="file"
            accept="image/*,application/pdf"
            onChange={handleReceiptFile}
            className="hidden"
          />

          {/* Text Input + Send Button (No Mic!) */}
          <form onSubmit={handleSubmit} className="flex items-center gap-2">
            <input
              type="text"
              value={textValue}
              disabled={isChatBusy}
              onChange={(e) => setTextValue(e.target.value)}
              placeholder={t.chat.placeholder}
              className="flex-1 min-w-0 min-h-[44px] px-3 text-sm text-[#1F1A1C] dark:text-[#F4EFEA] placeholder:text-[#6B5E62] dark:placeholder:text-[#A89CA0] bg-transparent focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={isChatBusy || !textValue.trim()}
              className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] disabled:opacity-50 text-white text-xs sm:text-sm font-semibold transition-colors shrink-0 cursor-pointer"
            >
              {isChatBusy ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
              <span className="hidden sm:inline">{t.chat.send}</span>
            </button>
          </form>
        </div>
      </div>

      {/* Image Lightbox */}
      {zoomedImg && (
        <div
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setZoomedImg(null)}
        >
          <div
            className="relative max-w-md w-full bg-[#1C191C] rounded-2xl overflow-hidden shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setZoomedImg(null)}
              aria-label="Close preview"
              className="absolute top-3 right-3 z-10 min-h-[40px] min-w-[40px] rounded-full bg-black/60 text-white flex items-center justify-center hover:bg-black/80 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
            <img
              src={zoomedImg}
              alt="Full attachment preview"
              referrerPolicy="no-referrer"
              className="w-full max-h-[80vh] object-contain"
            />
          </div>
        </div>
      )}
    </div>
  );
}
