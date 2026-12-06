import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Check,
  CheckCircle2,
  ClipboardList,
  Clock,
  Loader2,
  MessageSquare,
  Package,
  Plus,
  Wallet,
} from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';
import { Transaction } from '../types/finance';
import { WhatsAppModal } from './WhatsAppModal';

function formatRM(val: number): string {
  return `RM ${val.toLocaleString('en-MY', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function DashboardTab() {
  const {
    t,
    summary,
    prepData,
    inventoryData,
    skuMargins,
    markOrderPaid,
    setActiveTab,
    sellerProfile,
    isLoadingData,
    isMutating,
  } = useSuaraKira();

  const [remindOrder, setRemindOrder] = useState<Transaction | null>(null);
  const [skuFilter, setSkuFilter] = useState<'all' | 'jar' | 'soft'>('all');
  const [checkedSkus, setCheckedSkus] = useState<Record<string, boolean>>({});

  const toggleSkuDone = (skuId: string) => {
    setCheckedSkus((prev) => ({ ...prev, [skuId]: !prev[skuId] }));
  };

  const visibleMargins = (skuMargins || []).filter((item) =>
    skuFilter === 'all' ? true : item.group === skuFilter
  );

  const stockItems = inventoryData?.stockItems || [];
  const lowStockCount =
    stockItems.length > 0
      ? (inventoryData?.lowStock || []).length
      : prepData?.shoppingAlertsCount || 0;

  return (
    <div className="space-y-6 pb-10">
      {/* Header Row */}
      <section className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold text-[#722F37] dark:text-[#E2B485]">
            {t.dashboard.kicker}
          </p>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#1F1A1C] dark:text-[#F4EFEA] mt-0.5">
            {t.dashboard.title}
          </h1>
          <p className="text-sm text-[#6B5E62] dark:text-[#A89CA0] mt-1">
            {sellerProfile.businessName} · {t.dashboard.subtitle}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setActiveTab('chat')}
          className="inline-flex items-center justify-center gap-2 min-h-[44px] px-4 py-2.5 rounded-xl bg-[#722F37] hover:bg-[#5A232A] dark:bg-[#A63A48] dark:hover:bg-[#BE4756] text-white text-sm font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer shadow-xs"
        >
          <Plus className="w-4 h-4" />
          <span>{t.dashboard.quickAddOrder}</span>
        </button>
      </section>

      {isLoadingData && (
        <div className="flex items-center gap-2.5 px-4 py-3 rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] text-xs font-semibold text-[#6B5E62] dark:text-[#A89CA0]">
          <Loader2 className="w-4 h-4 animate-spin text-[#722F37] dark:text-[#E2B485]" />
          <span>{t.common.loading}</span>
        </div>
      )}

      {/* 4 Cash-Basis Metric Cards */}
      <section
        aria-label="Cash-Basis Summary"
        className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"
      >
        {/* 1. Money Collected */}
        <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-sm font-semibold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.dashboard.moneyCollected}
            </span>
            <div className="w-8 h-8 rounded-xl bg-[#2D6A4F]/10 dark:bg-[#40916C]/15 text-[#2D6A4F] dark:text-[#40916C] flex items-center justify-center shrink-0">
              <ArrowUpRight className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <p className="text-2xl font-bold font-mono tabular-nums text-[#2D6A4F] dark:text-[#40916C] tracking-tight">
              {formatRM(summary.moneyCollected)}
            </p>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1">
              {t.dashboard.moneyCollectedSub}
            </p>
          </div>
        </div>

        {/* 2. Outstanding / Unpaid */}
        <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-sm font-semibold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.dashboard.outstanding}
            </span>
            <div className="w-8 h-8 rounded-xl bg-[#B45309]/10 dark:bg-[#E08E45]/15 text-[#B45309] dark:text-[#E08E45] flex items-center justify-center shrink-0">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <p className="text-2xl font-bold font-mono tabular-nums text-[#B45309] dark:text-[#E08E45] tracking-tight">
              {formatRM(summary.outstanding)}
            </p>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1 tabular-nums">
              {summary.unpaidCount} {t.dashboard.ordersWaiting}
            </p>
          </div>
        </div>

        {/* 3. Recorded Expenses */}
        <div className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-sm font-semibold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.dashboard.recordedExpenses}
            </span>
            <div className="w-8 h-8 rounded-xl bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#A63A48] flex items-center justify-center shrink-0">
              <ArrowDownRight className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <p className="text-2xl font-bold font-mono tabular-nums text-[#722F37] dark:text-[#A63A48] tracking-tight">
              {formatRM(summary.recordedExpenses)}
            </p>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1">
              {t.dashboard.recordedExpensesSub}
            </p>
          </div>
        </div>

        {/* 4. Cash After Expenses */}
        <div className="bg-[#722F37] dark:bg-[#2D1B20] text-white rounded-2xl border border-[#5A232A] dark:border-[#A63A48]/40 p-5 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-2">
            <span className="text-sm font-semibold text-[#F4EFEA]">
              {t.dashboard.cashAfterExpenses}
            </span>
            <div className="w-8 h-8 rounded-xl bg-white/15 text-[#E2B485] flex items-center justify-center shrink-0">
              <Wallet className="w-4 h-4" />
            </div>
          </div>
          <div className="mt-4">
            <p className="text-2xl font-bold font-mono tabular-nums text-white tracking-tight">
              {formatRM(summary.cashAfterExpenses)}
            </p>
            <p className="text-xs text-[#F3E8EA]/80 mt-1">
              {t.dashboard.cashAfterExpensesSub}
            </p>
          </div>
        </div>
      </section>

      {/* Primary Operational Row: Tomorrow's Prep & Restock List + Needs Attention */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Tomorrow's Prep & Restock List Card (Core Daily Value) */}
        <section className="xl:col-span-7 bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 sm:p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-[#D4A373]/20 dark:bg-[#E2B485]/15 text-[#8A5A2B] dark:text-[#E2B485] flex items-center justify-center shrink-0">
                <ClipboardList className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-base sm:text-lg font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                  {t.dashboard.prepTitle}
                </h2>
                <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-0.5">
                  {t.dashboard.prepSubtitle} · {prepData.activeOrdersCount} active orders
                </p>
              </div>
            </div>

            {lowStockCount > 0 && (
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#B45309] dark:text-[#E08E45] whitespace-nowrap shrink-0">
                <AlertTriangle className="w-3.5 h-3.5" />
                <span className="tabular-nums">
                  {lowStockCount} {t.dashboard.buyAlert}
                </span>
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5 pt-1">
            {/* Prep Queue by SKU & Size */}
            <div className="space-y-3">
              <p className="text-xs font-bold text-[#6B5E62] dark:text-[#A89CA0]">
                {t.dashboard.bakeQueue}
              </p>
              {prepData.bakeQueue.length === 0 ? (
                <div className="py-6 px-4 text-center rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C]">
                  <p className="text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                    {t.dashboard.emptyPrepTitle}
                  </p>
                  <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] mt-1">
                    {t.dashboard.emptyPrepBody}
                  </p>
                </div>
              ) : (
                <div className="divide-y divide-[#E7E2DD] dark:divide-[#2E282C] border-t border-b border-[#E7E2DD] dark:border-[#2E282C]">
                  {prepData.bakeQueue.map((item) => {
                    const done = Boolean(checkedSkus[item.skuId]);
                    return (
                      <button
                        key={item.skuId}
                        type="button"
                        onClick={() => toggleSkuDone(item.skuId)}
                        className="w-full py-2.5 min-h-[44px] flex items-center justify-between gap-3 text-left cursor-pointer group"
                      >
                        <span className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`w-5 h-5 rounded-md border flex items-center justify-center shrink-0 transition-colors ${
                              done
                                ? 'bg-[#2D6A4F] dark:bg-[#40916C] border-[#2D6A4F] dark:border-[#40916C] text-white'
                                : 'border-[#D4A373] dark:border-[#E2B485]/60 group-hover:border-[#722F37]'
                            }`}
                          >
                            {done && <Check className="w-3.5 h-3.5" />}
                          </span>
                          <span
                            className={`text-sm font-medium truncate ${
                              done
                                ? 'line-through text-[#6B5E62] dark:text-[#A89CA0]'
                                : 'text-[#1F1A1C] dark:text-[#F4EFEA]'
                            }`}
                          >
                            {item.name}
                          </span>
                        </span>
                        <span className="font-mono tabular-nums text-sm font-bold text-[#722F37] dark:text-[#E2B485] whitespace-nowrap shrink-0">
                          × {item.quantity}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Calculated Required Stock & Inventory Alerts */}
            <div className="space-y-3">
              <div className="flex items-center gap-1.5 text-xs font-bold text-[#6B5E62] dark:text-[#A89CA0]">
                <Package className="w-3.5 h-3.5" />
                <span>{t.dashboard.ingredientsNeeded}</span>
              </div>
              {stockItems.length > 0 ? (
                <div className="divide-y divide-[#E7E2DD] dark:divide-[#2E282C] border-t border-b border-[#E7E2DD] dark:border-[#2E282C] max-h-[290px] overflow-y-auto pr-1">
                  {skuMargins.map((sku) => {
                    const stock = stockItems.find(
                      (s) => s.stockItemId === sku.stockItemId
                    );
                    const stockQty = stock?.stockQty ?? 0;
                    const reorderAt = stock?.reorderAt ?? 0;
                    const low = stock?.lowStock ?? false;
                    return (
                      <div
                      key={sku.skuId}
                      className="py-2.5 flex items-center justify-between gap-3 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] truncate">
                          {sku.name}
                        </p>
                        <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] font-mono tabular-nums">
                          {t.dashboard.stockLabel} {stockQty} ·{' '}
                          {t.dashboard.reorderAtLabel} {reorderAt}
                        </p>
                      </div>
                      {low ? (
                        <span className="font-mono tabular-nums font-bold text-[#B45309] dark:text-[#E08E45] whitespace-nowrap shrink-0">
                          {t.dashboard.buyAlert}
                        </span>
                      ) : (
                        <span className="font-semibold text-[#2D6A4F] dark:text-[#40916C] whitespace-nowrap shrink-0">
                          {t.dashboard.okLabel}
                        </span>
                      )}
                      </div>
                    );
                  })}
                </div>
              ) : prepData.shoppingList.length > 0 ? (
                <div className="divide-y divide-[#E7E2DD] dark:divide-[#2E282C] border-t border-b border-[#E7E2DD] dark:border-[#2E282C] max-h-[290px] overflow-y-auto pr-1">
                  {prepData.shoppingList.map((ing) => (
                    <div
                      key={ing.key}
                      className="py-2.5 flex items-center justify-between gap-3 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-semibold text-[#1F1A1C] dark:text-[#F4EFEA] truncate">
                          {ing.label}
                        </p>
                        <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] font-mono tabular-nums">
                          {t.dashboard.needLabel} {ing.required}
                          {ing.unit} · {t.dashboard.stockLabel} {ing.inPantry}
                          {ing.unit}
                        </p>
                      </div>
                      {ing.needsShopping ? (
                        <span className="font-mono tabular-nums font-bold text-[#B45309] dark:text-[#E08E45] whitespace-nowrap shrink-0">
                          {t.dashboard.restockPrefix}
                          {ing.deficit}
                          {ing.unit}
                        </span>
                      ) : (
                        <span className="font-semibold text-[#2D6A4F] dark:text-[#40916C] whitespace-nowrap shrink-0">
                          {t.dashboard.okLabel}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="py-6 px-4 text-center rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C]">
                  <p className="text-xs font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                    {t.dashboard.emptyStockTitle}
                  </p>
                  <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] mt-1">
                    {t.dashboard.emptyStockBody}
                  </p>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Needs Attention (Unpaid Customers List) */}
        <section className="xl:col-span-5 bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 sm:p-6 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-base sm:text-lg font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                {t.dashboard.unpaidTitle}
              </h2>
              <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-0.5">
                {t.dashboard.unpaidSubtitle}
              </p>
            </div>
            {summary.unpaidCount > 0 && (
              <span className="font-mono tabular-nums text-sm font-bold text-[#B45309] dark:text-[#E08E45] whitespace-nowrap shrink-0">
                {formatRM(summary.outstanding)}
              </span>
            )}
          </div>

          {summary.unpaidOrders.length === 0 ? (
            <div className="py-10 px-4 text-center rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C]">
              <CheckCircle2 className="w-8 h-8 text-[#2D6A4F] dark:text-[#40916C] mx-auto mb-2.5" />
              <p className="text-sm font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                {t.dashboard.allSettledTitle}
              </p>
              <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1">
                {t.dashboard.allSettledBody}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              <AnimatePresence initial={false}>
                {summary.unpaidOrders.map((order: Transaction) => {
                  const balance = Math.max(
                    0,
                    order.totalAmount - order.paidAmount
                  );
                  return (
                    <motion.div
                      key={order.id}
                      layout
                      initial={{ opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{
                        opacity: 0,
                        x: 20,
                        transition: { duration: 0.2 },
                      }}
                      className="rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-[#FAF8F6] dark:bg-[#121113]/70 p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 text-sm">
                            <span className="font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
                              {order.counterparty}
                            </span>
                            <span aria-hidden="true" className="text-[#6B5E62]">
                              ·
                            </span>
                            <span className="text-xs font-semibold text-[#B45309] dark:text-[#E08E45]">
                              {order.paymentStatus === 'partial'
                                ? t.dashboard.partialLabel
                                : t.dashboard.unpaidLabel}
                            </span>
                          </div>
                          <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-1 leading-snug">
                            {order.itemSummary}
                          </p>
                          <p className="text-[11px] text-[#6B5E62] dark:text-[#A89CA0] mt-1">
                            {order.pickupSlot || order.date}
                            {order.paidAmount > 0 &&
                              ` · Paid RM${order.paidAmount.toFixed(2)}`}
                          </p>
                        </div>

                        <p className="font-mono tabular-nums text-base font-bold text-[#B45309] dark:text-[#E08E45] whitespace-nowrap shrink-0">
                          {formatRM(balance)}
                        </p>
                      </div>

                      <div className="grid grid-cols-2 gap-2">
                        <button
                          type="button"
                          onClick={() => setRemindOrder(order)}
                          className="inline-flex items-center justify-center gap-1.5 min-h-[42px] px-3 py-2 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] hover:bg-[#F3E8EA]/50 dark:hover:bg-[#2D1B20] text-[#1F1A1C] dark:text-[#F4EFEA] text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer"
                        >
                          <MessageSquare className="w-3.5 h-3.5 text-[#2D6A4F] dark:text-[#40916C] shrink-0" />
                          <span>{t.dashboard.whatsappRemind}</span>
                        </button>
                        <button
                          type="button"
                          disabled={isMutating}
                          onClick={() => void markOrderPaid(order.id)}
                          className="inline-flex items-center justify-center gap-1.5 min-h-[42px] px-3 py-2 rounded-xl bg-[#2D6A4F] hover:bg-[#23543E] dark:bg-[#40916C] dark:hover:bg-[#357A5B] disabled:opacity-60 active:scale-[0.98] text-white text-xs font-semibold transition-all whitespace-nowrap cursor-pointer"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                          <span>{t.dashboard.markPaid}</span>
                        </button>
                      </div>
                    </motion.div>
                  );
                })}
              </AnimatePresence>
            </div>
          )}
        </section>
      </div>

      {/* Auto Unit Costing & Margin Snapshot */}
      <section className="bg-white dark:bg-[#1C191C] rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] p-5 sm:p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base sm:text-lg font-bold text-[#1F1A1C] dark:text-[#F4EFEA]">
              {t.dashboard.marginTitle}
            </h2>
            <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] mt-0.5">
              {t.dashboard.marginSubtitle}
            </p>
          </div>

          <div
            role="tablist"
            aria-label="Filter product SKUs"
            className="inline-flex items-center p-1 rounded-xl bg-[#FAF8F6] dark:bg-[#121113] border border-[#E7E2DD] dark:border-[#2E282C] self-start sm:self-auto"
          >
            {(
              [
                { key: 'all', label: t.dashboard.filterAll },
                { key: 'jar', label: t.dashboard.filterJars },
                { key: 'soft', label: t.dashboard.filterSoft },
              ] as const
            ).map((tab) => (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={skuFilter === tab.key}
                onClick={() => setSkuFilter(tab.key)}
                className={`px-3 py-1.5 min-h-[34px] text-xs font-semibold rounded-lg transition-colors whitespace-nowrap cursor-pointer ${
                  skuFilter === tab.key
                    ? 'bg-[#722F37] dark:bg-[#A63A48] text-white'
                    : 'text-[#6B5E62] dark:text-[#A89CA0] hover:text-[#1F1A1C] dark:hover:text-[#F4EFEA]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-[#E7E2DD] dark:border-[#2E282C] text-xs text-[#6B5E62] dark:text-[#A89CA0]">
                <th className="py-2.5 pr-4 font-semibold">{t.dashboard.colSku}</th>
                <th className="py-2.5 px-3 text-right font-semibold whitespace-nowrap">
                  {t.dashboard.colPrice}
                </th>
                <th className="py-2.5 px-3 text-right font-semibold whitespace-nowrap">
                  {t.dashboard.colCost}
                </th>
                <th className="py-2.5 pl-3 text-right font-semibold whitespace-nowrap">
                  {t.dashboard.colMargin}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E7E2DD]/70 dark:divide-[#2E282C]">
              {visibleMargins.length === 0 ? (
                <tr>
                  <td
                    colSpan={4}
                    className="py-8 text-center text-xs text-[#6B5E62] dark:text-[#A89CA0]"
                  >
                    {t.dashboard.emptyMargins}
                  </td>
                </tr>
              ) : (
                visibleMargins.map((sku) => (
                  <tr
                    key={sku.skuId}
                    className="hover:bg-[#FAF8F6] dark:hover:bg-[#121113]/50 transition-colors"
                  >
                    <td className="py-3 pr-4 font-medium text-[#1F1A1C] dark:text-[#F4EFEA]">
                      {sku.name}
                    </td>
                    <td className="py-3 px-3 text-right font-mono tabular-nums text-[#1F1A1C] dark:text-[#F4EFEA] whitespace-nowrap">
                      RM {Number(sku.unitPrice || 0).toFixed(2)}
                    </td>
                    <td className="py-3 px-3 text-right font-mono tabular-nums text-[#6B5E62] dark:text-[#A89CA0] whitespace-nowrap">
                      RM {Number(sku.estimatedCost || 0).toFixed(2)}
                    </td>
                    <td className="py-3 pl-3 text-right whitespace-nowrap">
                      <span className="inline-flex items-center justify-end gap-2 font-mono tabular-nums font-bold text-[#2D6A4F] dark:text-[#40916C]">
                        <span>{sku.marginPct}%</span>
                        <span className="hidden sm:inline-block w-14 h-1.5 rounded-full bg-[#E7E2DD] dark:bg-[#2E282C] overflow-hidden">
                          <span
                            className="block h-full bg-[#2D6A4F] dark:bg-[#40916C] rounded-full"
                            style={{
                              width: `${Math.min(100, Math.max(0, sku.marginPct))}%`,
                            }}
                          />
                        </span>
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {remindOrder && (
        <WhatsAppModal
          key={remindOrder.id}
          order={remindOrder}
          onClose={() => setRemindOrder(null)}
        />
      )}
    </div>
  );
}
