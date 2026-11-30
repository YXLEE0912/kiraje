import { CheckCircle2, Info, RotateCcw, X } from 'lucide-react';
import { useSuaraKira } from '../context/SuaraKiraContext';

export function Toast() {
  const { toast, dismissToast, undoLastMarkPaid, t } = useSuaraKira();
  if (!toast) return null;

  const hasUndo = Boolean(toast.undoPayload);

  return (
    <div
      role="status"
      aria-live="polite"
      className="no-print fixed bottom-5 right-4 sm:right-6 z-50 w-[calc(100%-2rem)] max-w-md"
    >
      <div className="relative overflow-hidden rounded-xl border border-[#2E282C] dark:border-[#3E3539] bg-[#1F1A1C] dark:bg-[#262124] text-[#F4EFEA] shadow-xl">
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5 text-sm font-medium leading-snug min-w-0">
            {toast.tone === 'amber' ? (
              <Info className="w-4 h-4 text-[#E08E45] shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 text-[#40916C] shrink-0" />
            )}
            <span>{toast.message}</span>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {hasUndo && (
              <button
                type="button"
                onClick={undoLastMarkPaid}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 min-h-[34px] rounded-lg bg-[#A63A48] hover:bg-[#BE4756] text-white text-xs font-bold transition-colors cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>{t.toast.undo}</span>
              </button>
            )}
            <button
              type="button"
              onClick={dismissToast}
              aria-label="Dismiss notification"
              className="p-1.5 rounded-lg text-[#A89CA0] hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* 5-second visual countdown bar when Undo is active */}
        {hasUndo && (
          <div className="h-1 w-full bg-white/10">
            <div
              key={toast.id}
              className="h-full bg-[#D4A373] animate-undo-bar"
            />
          </div>
        )}
      </div>
    </div>
  );
}
