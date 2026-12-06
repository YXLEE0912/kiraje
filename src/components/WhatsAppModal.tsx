import { useState } from 'react';
import { Check, Copy, ExternalLink, MessageSquare, X } from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';
import { Transaction } from '../types/finance';

interface WhatsAppModalProps {
  order: Transaction | null;
  onClose: () => void;
}

export function WhatsAppModal({ order, onClose }: WhatsAppModalProps) {
  const { sellerProfile, t } = useSuaraKira();
  const balance = order
    ? Math.max(0, Number(order.totalAmount || 0) - Number(order.paidAmount || 0))
    : 0;

  const defaultMsg = order
    ? `Hi ${order.counterparty} 😊 Gentle reminder for your order (${order.itemSummary}) — balance RM${balance.toFixed(
        2
      )}.\n\nBoleh transfer bila senang ke:\n${sellerProfile.duitNowId}\n(${sellerProfile.bankName})\n\nThank you so much!`
    : '';

  const [messageText, setMessageText] = useState(defaultMsg);
  const [copied, setCopied] = useState(false);

  if (!order) return null;

  const phone = order.phone ? order.phone.replace(/\D/g, '') : '';
  const waHref = phone
    ? `https://wa.me/${phone}?text=${encodeURIComponent(messageText)}`
    : `https://wa.me/?text=${encodeURIComponent(messageText)}`;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(messageText);
    } catch {
      // ignore clipboard errors in restricted frames
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div
      className="no-print fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/55 backdrop-blur-xs p-0 sm:p-4"
      onClick={onClose}
    >
      <div
        className="w-full sm:max-w-md bg-white dark:bg-[#1C191C] rounded-t-3xl sm:rounded-2xl border border-[#E7E2DD] dark:border-[#2E282C] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sm:hidden w-10 h-1.5 bg-[#E7E2DD] dark:bg-[#2E282C] rounded-full mx-auto mt-3" />

        <div className="px-5 py-4 border-b border-[#E7E2DD] dark:border-[#2E282C] flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#F3E8EA] dark:bg-[#2D1B20] text-[#722F37] dark:text-[#A63A48] flex items-center justify-center shrink-0">
              <MessageSquare className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-base font-bold text-[#1F1A1C] dark:text-[#F4EFEA] truncate">
                {t.whatsapp.title}
              </h3>
              <p className="text-xs text-[#6B5E62] dark:text-[#A89CA0] font-mono tabular-nums">
                {order.counterparty} · RM {balance.toFixed(2)}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-xl text-[#6B5E62] dark:text-[#A89CA0] hover:bg-[#FAF8F6] dark:hover:bg-[#121113] cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="bg-[#FAF8F6] dark:bg-[#121113] rounded-xl p-3.5 border border-[#E7E2DD] dark:border-[#2E282C]">
            <textarea
              value={messageText}
              onChange={(e) => setMessageText(e.target.value)}
              rows={6}
              aria-label="WhatsApp reminder message"
              className="w-full bg-transparent resize-none focus:outline-none text-sm text-[#1F1A1C] dark:text-[#F4EFEA] leading-relaxed"
            />
            <p className="text-right text-[11px] text-[#6B5E62] dark:text-[#A89CA0] mt-1">
              {t.whatsapp.editHint}
            </p>
          </div>

          <div className="flex flex-col sm:flex-row gap-2.5">
            <button
              type="button"
              onClick={handleCopy}
              className="flex-1 inline-flex items-center justify-center gap-2 min-h-[44px] px-4 py-2.5 rounded-xl border border-[#E7E2DD] dark:border-[#2E282C] bg-white dark:bg-[#1C191C] hover:bg-[#FAF8F6] dark:hover:bg-[#121113] text-[#1F1A1C] dark:text-[#F4EFEA] text-sm font-semibold transition-colors cursor-pointer"
            >
              {copied ? (
                <>
                  <Check className="w-4 h-4 text-[#2D6A4F] dark:text-[#40916C]" />
                  <span>{t.whatsapp.copied}</span>
                </>
              ) : (
                <>
                  <Copy className="w-4 h-4" />
                  <span>{t.whatsapp.copy}</span>
                </>
              )}
            </button>
            <a
              href={waHref}
              target="_blank"
              rel="noopener noreferrer"
              className="flex-1 inline-flex items-center justify-center gap-2 min-h-[44px] px-4 py-2.5 rounded-xl bg-[#2D6A4F] hover:bg-[#23543E] dark:bg-[#40916C] dark:hover:bg-[#357a5b] text-white text-sm font-semibold transition-colors"
            >
              <span>{t.whatsapp.openWa}</span>
              <ExternalLink className="w-4 h-4" />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
