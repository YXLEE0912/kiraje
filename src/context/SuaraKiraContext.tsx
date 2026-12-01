import React, {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { AppLang, TRANSLATIONS } from '../i18n/translations';
import {
  askBusinessAssistant,
  buildReceiptDraft,
  computeDashboardSummary,
  computePrepAndShoppingList,
  computeSkuMargins,
  DEMO_WHATSAPP_SAMPLE,
  formatMathFormula,
  getInitialState,
  parseOrderCsv,
  parseWhatsAppOrder,
} from '../services/api.js';
import { SAMPLE_GOOGLE_FORM_CSV } from '../mocks/mockData.js';
import {
  ChatMessage,
  CsvBatchOrderRow,
  OrderDraft,
  ReceiptDraft,
  SellerProfile,
  TabKey,
  ThemeMode,
  Transaction,
} from '../types/finance';

interface UndoPayload {
  txId: string;
  previousTx: Transaction;
}

export interface ToastState {
  id: number;
  message: string;
  tone: 'sage' | 'merlot' | 'amber';
  undoPayload?: UndoPayload;
}

interface SuaraKiraContextValue {
  activeTab: TabKey;
  setActiveTab: (tab: TabKey) => void;
  lang: AppLang;
  setLang: (lang: AppLang) => void;
  t: (typeof TRANSLATIONS)[AppLang];
  theme: ThemeMode;
  toggleTheme: () => void;
  setTheme: (theme: ThemeMode) => void;
  transactions: Transaction[];
  summary: ReturnType<typeof computeDashboardSummary>;
  prepData: ReturnType<typeof computePrepAndShoppingList>;
  skuMargins: ReturnType<typeof computeSkuMargins>;
  sellerProfile: SellerProfile;
  setSellerProfile: React.Dispatch<React.SetStateAction<SellerProfile>>;
  historicalYtd: ReturnType<typeof getInitialState>['historicalYtd'];
  chatMessages: ChatMessage[];
  exportModalOpen: boolean;
  setExportModalOpen: (open: boolean) => void;
  markOrderPaid: (txId: string) => void;
  undoLastMarkPaid: () => void;
  resolveReviewFlag: (
    txId: string,
    updatedTotal: number,
    updatedPaid: number
  ) => void;
  saveOrderDraft: (messageId: string, draft: OrderDraft) => void;
  saveCsvBatchDraft: (messageId: string, rows: CsvBatchOrderRow[]) => void;
  saveReceiptDraft: (messageId: string, draft: ReceiptDraft) => void;
  cancelChatDraft: (messageId: string) => void;
  sendChatTextOrOrder: (rawText: string) => void;
  uploadWhatsAppScreenshot: (imageUrl?: string, customText?: string) => void;
  importCsvText: (csvText?: string, fileName?: string) => void;
  uploadReceiptPhoto: (imageUrl?: string, fileName?: string) => void;
  toast: ToastState | null;
  dismissToast: () => void;
  showNotice: (message: string, tone?: 'sage' | 'merlot' | 'amber') => void;
}

const SuaraKiraContext = createContext<SuaraKiraContextValue | null>(null);

function formatClock(): string {
  return new Date().toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function SuaraKiraProvider({ children }: { children: React.ReactNode }) {
  const initial = useMemo(() => getInitialState(), []);

  const [activeTab, setActiveTab] = useState<TabKey>('dashboard');
  const [lang, setLangState] = useState<AppLang>(() => {
    try {
      const saved =
        window.localStorage.getItem('kiraje_lang') ||
        window.localStorage.getItem('suarakira_lang');
      return saved === 'bm' ? 'bm' : 'en';
    } catch {
      return 'en';
    }
  });

  const [theme, setThemeState] = useState<ThemeMode>(() => {
    try {
      const saved =
        window.localStorage.getItem('kiraje_theme') ||
        window.localStorage.getItem('suarakira_theme');
      return saved === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });

  const [transactions, setTransactions] = useState<Transaction[]>(
    initial.transactions as Transaction[]
  );
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>(
    initial.chatMessages as ChatMessage[]
  );
  const [sellerProfile, setSellerProfile] = useState<SellerProfile>(
    initial.sellerProfile as SellerProfile
  );
  const [exportModalOpen, setExportModalOpen] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);
  const [receiptCounter, setReceiptCounter] = useState(5);

  const toastTimerRef = useRef<number | null>(null);

  // Sync theme to <html class="dark"> & localStorage
  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      window.localStorage.setItem('kiraje_theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  // Keep browser tab title synced with KiraJe bilingual tagline
  useEffect(() => {
    document.title = `KiraJe — ${TRANSLATIONS[lang].tagline}`;
  }, [lang]);

  const setLang = (next: AppLang) => {
    setLangState(next);
    try {
      window.localStorage.setItem('kiraje_lang', next);
    } catch {
      // ignore
    }
  };

  const setTheme = (next: ThemeMode) => setThemeState(next);
  const toggleTheme = () =>
    setThemeState((prev) => (prev === 'light' ? 'dark' : 'light'));

  const dismissToast = () => {
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
      toastTimerRef.current = null;
    }
    setToast(null);
  };

  const showToast = (
    message: string,
    tone: 'sage' | 'merlot' | 'amber' = 'sage',
    undoPayload?: UndoPayload,
    durationMs = 3600
  ) => {
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
    }
    const id = Date.now();
    setToast({ id, message, tone, undoPayload });
    toastTimerRef.current = window.setTimeout(() => {
      setToast((curr) => (curr && curr.id === id ? null : curr));
    }, durationMs);
  };

  const summary = useMemo(
    () => computeDashboardSummary(transactions),
    [transactions]
  );
  const prepData = useMemo(
    () => computePrepAndShoppingList(transactions),
    [transactions]
  );
  const skuMargins = useMemo(() => computeSkuMargins(), []);

  // Mark Paid with 5-second Undo Toast
  const markOrderPaid = (txId: string) => {
    const target = transactions.find((t) => t.id === txId);
    if (!target) return;

    const previousSnapshot: Transaction = { ...target };
    const settledDiff = Math.max(0, target.totalAmount - target.paidAmount);

    setTransactions((prev) =>
      prev.map((tx) =>
        tx.id === txId
          ? {
              ...tx,
              paidAmount: tx.totalAmount,
              paymentStatus: 'paid',
              pendingDays: 0,
              needsReview: false,
              reviewReason: undefined,
              trustCheckSummary: `${tx.trustCheckSummary.split('|')[0].trim()} | Settled in full ✓`,
            }
          : tx
      )
    );

    const msg =
      lang === 'bm'
        ? `${target.counterparty} (+RM ${settledDiff.toFixed(2)}) dipindahkan ke Wang Masuk.`
        : `Marked ${target.counterparty} paid (+RM ${settledDiff.toFixed(2)} moved to Money Collected).`;

    showToast(msg, 'sage', { txId, previousTx: previousSnapshot }, 5000);
  };

  const undoLastMarkPaid = () => {
    if (!toast?.undoPayload) return;
    const { txId, previousTx } = toast.undoPayload;
    setTransactions((prev) =>
      prev.map((tx) => (tx.id === txId ? previousTx : tx))
    );
    dismissToast();
    showToast(
      lang === 'bm'
        ? `Status ${previousTx.counterparty} dikembalikan.`
        : `Restored ${previousTx.counterparty} to Outstanding.`,
      'amber',
      undefined,
      2600
    );
  };

  const resolveReviewFlag = (
    txId: string,
    updatedTotal: number,
    updatedPaid: number
  ) => {
    const safeTotal = Math.max(0, Number(updatedTotal.toFixed(2)));
    const safePaid = Math.min(
      safeTotal,
      Math.max(0, Number(updatedPaid.toFixed(2)))
    );
    const nextStatus =
      safePaid >= safeTotal ? 'paid' : safePaid > 0 ? 'partial' : 'unpaid';

    setTransactions((prev) =>
      prev.map((tx) =>
        tx.id === txId
          ? {
              ...tx,
              totalAmount: safeTotal,
              paidAmount: safePaid,
              paymentStatus: nextStatus,
              needsReview: false,
              reviewReason: undefined,
              trustCheckSummary: `Manually verified: Total RM${safeTotal.toFixed(
                2
              )}, Paid RM${safePaid.toFixed(2)} ✓ Verified`,
            }
          : tx
      )
    );

    showToast(
      lang === 'bm'
        ? 'Rekod disahkan dan amaran Perlu Semak selesai.'
        : 'Record verified and Needs Review flag cleared.',
      'sage'
    );
  };

  const saveOrderDraft = (messageId: string, draft: OrderDraft) => {
    const computedTotal = Number(
      draft.items
        .reduce((s, it) => s + Number(it.quantity) * Number(it.unitPrice), 0)
        .toFixed(2)
    );
    const safePaid =
      draft.paymentStatus === 'paid'
        ? computedTotal
        : draft.paymentStatus === 'unpaid'
        ? 0
        : Math.min(computedTotal, Math.max(0, Number(draft.paidAmount || 0)));

    const newTx: Transaction = {
      id: `TX-2026-11${String(Date.now()).slice(-3)}`,
      month: '2026-11',
      date: '30 Nov 2026',
      type: 'sale',
      counterparty: draft.customer.trim() || 'Customer Walk-In',
      phone: '60123456799',
      pickupSlot: draft.pickupSlot || 'Friday 12PM–3PM',
      isUpcomingPickup: true,
      paymentMethod:
        draft.paymentStatus === 'paid' ? 'DuitNow QR' : 'Pending Transfer',
      items: draft.items,
      itemSummary: draft.items
        .map((i) => `${i.name} × ${i.quantity}`)
        .join(', '),
      totalAmount: computedTotal,
      paidAmount: safePaid,
      paymentStatus: draft.paymentStatus,
      pendingDays: safePaid < computedTotal ? 0 : undefined,
      needsReview: false,
      inputSource: draft.inputSource,
      inputMethodLabel:
        draft.inputSource === 'whatsapp_screenshot'
          ? 'WhatsApp Screenshot'
          : 'WhatsApp Text Parse',
      rawProofText: draft.rawProofText,
      proofImage: draft.proofImage || null,
      trustCheckSummary: formatMathFormula(draft.items),
      duplicateCheckPassed: true,
    };

    setTransactions((prev) => [newTx, ...prev]);
    setChatMessages((prev) =>
      prev.map((m) =>
        m.id === messageId && m.orderDraft
          ? {
              ...m,
              orderDraft: {
                ...draft,
                paidAmount: safePaid,
                status: 'saved',
              },
            }
          : m
      )
    );

    showToast(
      lang === 'bm'
        ? `Tempahan ${newTx.counterparty} (RM ${computedTotal.toFixed(2)}) disimpan ke Buku Tunai & Senarai Stok!`
        : `Saved ${newTx.counterparty} (RM ${computedTotal.toFixed(2)}) to Cash Book & Prep List!`
    );
  };

  const saveCsvBatchDraft = (messageId: string, rows: CsvBatchOrderRow[]) => {
    const selected = rows.filter((r) => r.included && r.items.length > 0);
    if (selected.length === 0) return;

    const nowBase = Date.now();
    const created: Transaction[] = selected.map((row, idx) => {
      const total = Number(
        row.items
          .reduce((s, it) => s + Number(it.quantity) * Number(it.unitPrice), 0)
          .toFixed(2)
      );
      const paid =
        row.paymentStatus === 'paid'
          ? total
          : row.paymentStatus === 'unpaid'
          ? 0
          : Math.min(total, Math.max(0, Number(row.paidAmount || 0)));

      return {
        id: `TX-2026-CSV${String(nowBase + idx).slice(-3)}`,
        month: '2026-11',
        date: '30 Nov 2026',
        type: 'sale',
        counterparty: row.customer,
        phone: `601799900${10 + idx}`,
        pickupSlot: row.pickupSlot,
        isUpcomingPickup: true,
        paymentMethod: row.paymentMethod,
        items: row.items,
        itemSummary: row.items
          .map((i) => `${i.name} × ${i.quantity}`)
          .join(', '),
        totalAmount: total,
        paidAmount: paid,
        paymentStatus: row.paymentStatus,
        pendingDays: paid < total ? 0 : undefined,
        needsReview: false,
        inputSource: 'csv_import',
        inputMethodLabel: 'Google Form CSV Import',
        rawProofText: row.rawProofText,
        trustCheckSummary: formatMathFormula(row.items),
        duplicateCheckPassed: true,
      };
    });

    setTransactions((prev) => [...created, ...prev]);
    setChatMessages((prev) =>
      prev.map((m) =>
        m.id === messageId && m.csvBatchDraft
          ? {
              ...m,
              csvBatchDraft: { ...m.csvBatchDraft, rows, status: 'saved' },
            }
          : m
      )
    );

    showToast(
      lang === 'bm'
        ? `${created.length} tempahan CSV disimpan ke Buku Tunai & Senarai Stok!`
        : `Imported ${created.length} verified CSV orders to Cash Book & Prep List!`
    );
  };

  const saveReceiptDraft = (messageId: string, draft: ReceiptDraft) => {
    const total = Number(
      draft.lineItems
        .reduce((s, li) => s + Number(li.amount || 0), 0)
        .toFixed(2)
    );

    const newTx: Transaction = {
      id: `TX-2026-EXP${String(Date.now()).slice(-3)}`,
      month: '2026-11',
      date: draft.date || '30 Nov 2026',
      type: 'expense',
      counterparty: draft.storeName.trim() || 'Inventory Supplier',
      itemSummary: draft.lineItems.map((i) => i.name).join(', '),
      totalAmount: total,
      paidAmount: total,
      paymentStatus: 'paid',
      expenseCategory: draft.category,
      needsReview: false,
      inputSource: 'receipt_ocr',
      inputMethodLabel: `Inventory Cost Receipt OCR (${draft.receiptId})`,
      receiptId: draft.receiptId,
      receiptImage: draft.imageUrl,
      lineItems: draft.lineItems,
      trustCheckSummary: `Receipt Sum Verified: ${draft.lineItems.length} items = RM${total.toFixed(
        2
      )} ✓ Verified`,
      duplicateCheckPassed: true,
    };

    setTransactions((prev) => [newTx, ...prev]);
    setChatMessages((prev) =>
      prev.map((m) =>
        m.id === messageId && m.receiptDraft
          ? { ...m, receiptDraft: { ...draft, status: 'saved' } }
          : m
      )
    );

    showToast(
      lang === 'bm'
        ? `Resit Kos Inventori ${draft.receiptId} (RM ${total.toFixed(2)}) disimpan ke Buku Tunai!`
        : `Saved Inventory Cost Receipt ${draft.receiptId} (RM ${total.toFixed(2)}) to Cash Book!`
    );
  };

  const cancelChatDraft = (messageId: string) => {
    setChatMessages((prev) =>
      prev.map((m) => {
        if (m.id !== messageId) return m;
        if (m.orderDraft)
          return { ...m, orderDraft: { ...m.orderDraft, status: 'cancelled' } };
        if (m.csvBatchDraft)
          return {
            ...m,
            csvBatchDraft: { ...m.csvBatchDraft, status: 'cancelled' },
          };
        if (m.receiptDraft)
          return {
            ...m,
            receiptDraft: { ...m.receiptDraft, status: 'cancelled' },
          };
        return m;
      })
    );
    showToast(
      lang === 'bm' ? 'Draf dibatalkan.' : 'Draft discarded.',
      'amber',
      undefined,
      2400
    );
  };

  const sendChatTextOrOrder = (rawText: string) => {
    const trimmed = rawText.trim();
    if (!trimmed) return;

    const ts = formatClock();
    const uid = Date.now();
    const userMsg: ChatMessage = {
      id: `u-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'text',
      text: trimmed,
    };

    // Check if it looks like a Q&A question first or a pasted WhatsApp cookie order
    const isLikelyQuestion =
      /\?|^(what|which|who|how|berapa|siapa|apa|mana|怎么|多少|谁|什么|哪些)/i.test(
        trimmed
      ) ||
      /(tekun|bsn|lhdn|form b|margin|profit|bake|prep|restock|stock|inventory|inventori|stok|bekalan|unpaid|belum bayar|document|dokumen|利润|贷款|报税|烤|库存|补货)/i.test(
        trimmed
      );

    if (!isLikelyQuestion) {
      const parsedOrder = parseWhatsAppOrder(trimmed, null);
      if (parsedOrder) {
        const aiCard: ChatMessage = {
          id: `a-${uid + 1}`,
          sender: 'ai',
          timestamp: ts,
          kind: 'order_card',
          orderDraft: parsedOrder as OrderDraft,
        };
        setChatMessages((prev) => [...prev, userMsg, aiCard]);
        return;
      }
    }

    const answer = askBusinessAssistant(trimmed, transactions);
    const aiReply: ChatMessage = {
      id: `a-${uid + 1}`,
      sender: 'ai',
      timestamp: ts,
      kind: 'text',
      text: answer.text,
      citations: answer.citations,
      includeDisclaimer: answer.includeDisclaimer,
    };
    setChatMessages((prev) => [...prev, userMsg, aiReply]);
  };

  const uploadWhatsAppScreenshot = (
    imageUrl?: string,
    customText?: string
  ) => {
    const ts = formatClock();
    const uid = Date.now();
    const img = imageUrl || DEMO_WHATSAPP_SAMPLE.imageUrl;
    const raw = customText || DEMO_WHATSAPP_SAMPLE.text;
    const parsed = parseWhatsAppOrder(raw, img);

    const userMsg: ChatMessage = {
      id: `wa-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'whatsapp_screenshot',
      imageUrl: img,
      text: raw,
      caption: 'WhatsApp Screenshot Uploaded',
    };

    const aiMsg: ChatMessage = {
      id: `wa-card-${uid + 1}`,
      sender: 'ai',
      timestamp: ts,
      kind: 'order_card',
      orderDraft: parsed as OrderDraft,
    };

    setChatMessages((prev) => [...prev, userMsg, aiMsg]);
  };

  const importCsvText = (csvText?: string, fileName?: string) => {
    const ts = formatClock();
    const uid = Date.now();
    const raw = csvText || SAMPLE_GOOGLE_FORM_CSV;
    const name = fileName || 'friday_cookie_preorders_form.csv';
    const rows = parseOrderCsv(raw);

    const userMsg: ChatMessage = {
      id: `csv-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'csv_upload',
      caption: name,
      text: `${rows.length} order rows detected from Google Form export`,
    };

    if (rows.length === 0) {
      const errReply: ChatMessage = {
        id: `csv-err-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'text',
        text: 'No valid order rows were found in that CSV. Expected columns: Timestamp, Customer Alias, Product SKUs & Sizes, Pickup Slot, Payment Method, Proof Link.',
      };
      setChatMessages((prev) => [...prev, userMsg, errReply]);
      return;
    }

    const aiMsg: ChatMessage = {
      id: `csv-card-${uid + 1}`,
      sender: 'ai',
      timestamp: ts,
      kind: 'csv_batch_card',
      csvBatchDraft: {
        fileName: name,
        rows: rows as CsvBatchOrderRow[],
        status: 'pending',
      },
    };
    setChatMessages((prev) => [...prev, userMsg, aiMsg]);
  };

  const uploadReceiptPhoto = (imageUrl?: string, fileName?: string) => {
    const ts = formatClock();
    const uid = Date.now();
    const draft = buildReceiptDraft(receiptCounter, imageUrl, fileName);
    setReceiptCounter((c) => c + 1);

    const total = draft.lineItems.reduce((s, li) => s + li.amount, 0);

    const userMsg: ChatMessage = {
      id: `rcpt-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'receipt_photo',
      imageUrl: draft.imageUrl,
      caption: `${draft.storeName} — RM ${total.toFixed(2)}`,
    };

    const aiMsg: ChatMessage = {
      id: `rcpt-card-${uid + 1}`,
      sender: 'ai',
      timestamp: ts,
      kind: 'receipt_card',
      receiptDraft: draft as ReceiptDraft,
    };

    setChatMessages((prev) => [...prev, userMsg, aiMsg]);
  };

  return (
    <SuaraKiraContext.Provider
      value={{
        activeTab,
        setActiveTab,
        lang,
        setLang,
        t: TRANSLATIONS[lang],
        theme,
        toggleTheme,
        setTheme,
        transactions,
        summary,
        prepData,
        skuMargins,
        sellerProfile,
        setSellerProfile,
        historicalYtd: initial.historicalYtd,
        chatMessages,
        exportModalOpen,
        setExportModalOpen,
        markOrderPaid,
        undoLastMarkPaid,
        resolveReviewFlag,
        saveOrderDraft,
        saveCsvBatchDraft,
        saveReceiptDraft,
        cancelChatDraft,
        sendChatTextOrOrder,
        uploadWhatsAppScreenshot,
        importCsvText,
        uploadReceiptPhoto,
        toast,
        dismissToast,
        showNotice: (msg, tone = 'sage') => showToast(msg, tone),
      }}
    >
      {children}
    </SuaraKiraContext.Provider>
  );
}

export function useSuaraKira() {
  const ctx = useContext(SuaraKiraContext);
  if (!ctx) {
    throw new Error('useSuaraKira must be used within SuaraKiraProvider');
  }
  return ctx;
}

