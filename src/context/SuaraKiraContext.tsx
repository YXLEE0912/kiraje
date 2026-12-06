import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { AppLang, TRANSLATIONS } from '../i18n/translations';
import {
  askBusinessAssistant,
  deleteTransaction,
  getBootstrap,
  getDashboardSummary,
  importCsv,
  saveTransactions,
  updateTransaction,
  uploadChat,
  uploadReceipt,
} from '../services/api.js';
import {
  ChatMessage,
  CsvBatchOrderRow,
  DashboardSummary,
  InventorySummary,
  OrderDraft,
  StockSummaryItem,
  PrepAndShoppingList,
  ReceiptDraft,
  SellerProfile,
  SkuMargin,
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

const EMPTY_SELLER_PROFILE: SellerProfile = {
  businessName: 'KiraJe Business',
  ownerAlias: 'Owner',
  ssmNumber: '—',
  location: 'Malaysia',
  duitNowId: '—',
  bankName: '—',
  reportPeriodMonthly: 'Current Period',
  reportPeriodAnnual: 'Current Year',
  reportPeriodWeekly: null,
};

const EMPTY_DASHBOARD_SUMMARY: DashboardSummary = {
  moneyCollected: 0,
  outstanding: 0,
  recordedExpenses: 0,
  cashAfterExpenses: 0,
  unpaidOrders: [],
  unpaidCount: 0,
  needsReviewCount: 0,
  salesCount: 0,
  expensesCount: 0,
  totalCount: 0,
  expenseBreakdown: [
    { category: 'Inventory', amount: 0, pct: 0 },
    { category: 'Packaging', amount: 0, pct: 0 },
    { category: 'Utilities', amount: 0, pct: 0 },
  ],
};

const EMPTY_PREP_DATA: PrepAndShoppingList = {
  activeOrdersCount: 0,
  bakeQueue: [],
  shoppingList: [],
  shoppingAlertsCount: 0,
};

const EMPTY_INVENTORY: InventorySummary = {
  stockItems: [],
  lowStock: [],
  totalStockValue: 0,
  bakeQueue: [],
  shoppingList: [],
};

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
  summary: DashboardSummary;
  prepData: PrepAndShoppingList;
  inventoryData: InventorySummary;
  stockItems: StockSummaryItem[];
  skuMargins: SkuMargin[];
  sellerProfile: SellerProfile;
  setSellerProfile: React.Dispatch<React.SetStateAction<SellerProfile>>;
  chatMessages: ChatMessage[];
  exportModalOpen: boolean;
  setExportModalOpen: (open: boolean) => void;
  isLoadingData: boolean;
  isMutating: boolean;
  isChatBusy: boolean;
  apiError: string | null;
  clearApiError: () => void;
  refreshWorkspace: () => Promise<void>;
  markOrderPaid: (txId: string) => Promise<void>;
  setOrderFulfillment: (
    txId: string,
    status: 'pending' | 'completed'
  ) => Promise<void>;
  undoLastMarkPaid: () => Promise<void>;
  resolveReviewFlag: (
    txId: string,
    updatedTotal: number,
    updatedPaid: number
  ) => Promise<void>;
  removeTransaction: (txId: string) => Promise<void>;
  editTransaction: (
    txId: string,
    patch: { items?: { skuId: string; quantity: number; unitPrice: number }[]; paymentStatus?: string; totalAmount?: number }
  ) => Promise<Transaction>;
  saveOrderDraft: (messageId: string, draft: OrderDraft) => Promise<void>;
  saveCsvBatchDraft: (
    messageId: string,
    rows: CsvBatchOrderRow[]
  ) => Promise<void>;
  saveReceiptDraft: (messageId: string, draft: ReceiptDraft) => Promise<void>;
  cancelChatDraft: (messageId: string) => void;
  sendChatTextOrOrder: (rawText: string) => Promise<void>;
  uploadWhatsAppScreenshot: (
    imageFile?: File,
    customText?: string
  ) => Promise<void>;
  importCsvFile: (file?: File) => Promise<void>;
  uploadReceiptPhoto: (imageFile?: File, fileName?: string) => Promise<void>;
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

function getErrorMessage(err: unknown): string {
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return 'Backend request failed';
}

export function SuaraKiraProvider({ children }: { children: React.ReactNode }) {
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

  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [summary, setSummary] = useState<DashboardSummary>(
    EMPTY_DASHBOARD_SUMMARY
  );
  const [prepData, setPrepData] =
    useState<PrepAndShoppingList>(EMPTY_PREP_DATA);
  const [inventoryData, setInventoryData] =
    useState<InventorySummary>(EMPTY_INVENTORY);
  const [skuMargins, setSkuMargins] = useState<SkuMargin[]>([]);
  const [sellerProfile, setSellerProfile] = useState<SellerProfile>(
    EMPTY_SELLER_PROFILE
  );
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [exportModalOpen, setExportModalOpen] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);

  const [isLoadingData, setIsLoadingData] = useState(true);
  const [isMutating, setIsMutating] = useState(false);
  const [isChatBusy, setIsChatBusy] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const toastTimerRef = useRef<number | null>(null);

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

  const dismissToast = useCallback(() => {
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
      toastTimerRef.current = null;
    }
    setToast(null);
  }, []);

  const showToast = useCallback(
    (
      message: string,
      tone: 'sage' | 'merlot' | 'amber' = 'sage',
      undoPayload?: UndoPayload,
      durationMs = 4000
    ) => {
      if (toastTimerRef.current) {
        window.clearTimeout(toastTimerRef.current);
      }
      const id = Date.now();
      setToast({ id, message, tone, undoPayload });
      toastTimerRef.current = window.setTimeout(() => {
        setToast((curr) => (curr && curr.id === id ? null : curr));
      }, durationMs);
    },
    []
  );

  const reportError = useCallback(
    (err: unknown) => {
      const msg = getErrorMessage(err);
      setApiError(msg);
      showToast(msg, 'merlot', undefined, 6000);
      return msg;
    },
    [showToast]
  );

  const clearApiError = useCallback(() => setApiError(null), []);

  const applySummaryPayload = useCallback(
    (summaryPayload: {
      dashboard?: DashboardSummary;
      prep?: PrepAndShoppingList;
      inventory?: InventorySummary | null;
      margins?: SkuMargin[];
    } | null) => {
      if (!summaryPayload) return;
      if (summaryPayload.dashboard) {
        setSummary({
          ...EMPTY_DASHBOARD_SUMMARY,
          ...summaryPayload.dashboard,
          unpaidOrders: Array.isArray(summaryPayload.dashboard.unpaidOrders)
            ? summaryPayload.dashboard.unpaidOrders
            : [],
          expenseBreakdown: Array.isArray(
            summaryPayload.dashboard.expenseBreakdown
          )
            ? summaryPayload.dashboard.expenseBreakdown
            : [],
        });
      }
      if (summaryPayload.prep) {
        setPrepData({
          ...EMPTY_PREP_DATA,
          ...summaryPayload.prep,
          bakeQueue: Array.isArray(summaryPayload.prep.bakeQueue)
            ? summaryPayload.prep.bakeQueue
            : [],
          shoppingList: Array.isArray(summaryPayload.prep.shoppingList)
            ? summaryPayload.prep.shoppingList
            : [],
        });
      }
      if (summaryPayload.inventory) {
        setInventoryData({
          ...EMPTY_INVENTORY,
          ...summaryPayload.inventory,
          stockItems: Array.isArray(summaryPayload.inventory.stockItems)
            ? summaryPayload.inventory.stockItems
            : [],
          lowStock: Array.isArray(summaryPayload.inventory.lowStock)
            ? summaryPayload.inventory.lowStock
            : [],
        });
      }
      if (Array.isArray(summaryPayload.margins)) {
        setSkuMargins(summaryPayload.margins);
      }
    },
    []
  );

  const refreshWorkspace = useCallback(async () => {
    setIsLoadingData(true);
    setApiError(null);
    try {
      const data = await getBootstrap();
      setTransactions(Array.isArray(data?.transactions) ? data.transactions : []);
      if (data?.sellerProfile) {
        setSellerProfile({ ...EMPTY_SELLER_PROFILE, ...data.sellerProfile });
      }
      applySummaryPayload(data?.summary || null);
    } catch (err) {
      reportError(err);
    } finally {
      setIsLoadingData(false);
    }
  }, [applySummaryPayload, reportError]);

  const refreshSummaryOnly = useCallback(async () => {
    const summaryData = await getDashboardSummary();
    applySummaryPayload(summaryData);
  }, [applySummaryPayload]);

  useEffect(() => {
    void refreshWorkspace();
  }, [refreshWorkspace]);

  const markOrderPaid = async (txId: string) => {
    const target = transactions.find((t) => t.id === txId);
    if (!target) return;

    const previousSnapshot: Transaction = { ...target };
    const settledDiff = Math.max(0, target.totalAmount - target.paidAmount);

    setIsMutating(true);
    setApiError(null);
    try {
      const updated = await updateTransaction(txId, { paymentStatus: 'paid' });
      setTransactions((prev) =>
        prev.map((tx) => (tx.id === txId ? updated : tx))
      );
      await refreshSummaryOnly();

      const msg =
        lang === 'bm'
          ? `${target.counterparty} (+RM ${settledDiff.toFixed(2)}) dipindahkan ke Wang Masuk.`
          : `Marked ${target.counterparty} paid (+RM ${settledDiff.toFixed(2)} moved to Money Collected).`;

      showToast(msg, 'sage', { txId, previousTx: previousSnapshot }, 5000);
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const setOrderFulfillment = async (
    txId: string,
    status: 'pending' | 'completed'
  ) => {
    setIsMutating(true);
    setApiError(null);
    try {
      const updated = await updateTransaction(txId, {
        fulfillmentStatus: status,
      });
      setTransactions((prev) =>
        prev.map((tx) => (tx.id === txId ? updated : tx))
      );
      await refreshSummaryOnly();
      const msg =
        status === 'completed'
          ? lang === 'bm'
            ? 'Tempahan selesai — stok dikemas kini.'
            : 'Order completed — stock updated.'
          : lang === 'bm'
            ? 'Tempahan dikembalikan ke Sediaan — stok dipulihkan.'
            : 'Order reverted to Preparing — stock restored.';
      showToast(msg, 'sage');
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const undoLastMarkPaid = async () => {
    if (!toast?.undoPayload) return;
    const { txId, previousTx } = toast.undoPayload;

    setIsMutating(true);
    setApiError(null);
    try {
      const restored = await updateTransaction(txId, {
        paymentStatus: previousTx.paymentStatus,
        paidAmount: previousTx.paidAmount,
        needsReview: previousTx.needsReview,
        reviewReasons: previousTx.reviewReasons || [],
      });
      setTransactions((prev) =>
        prev.map((tx) => (tx.id === txId ? restored : tx))
      );
      await refreshSummaryOnly();
      dismissToast();
      showToast(
        lang === 'bm'
          ? `Status ${previousTx.counterparty} dikembalikan.`
          : `Restored ${previousTx.counterparty} to Outstanding.`,
        'amber',
        undefined,
        2600
      );
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const resolveReviewFlag = async (
    txId: string,
    updatedTotal: number,
    updatedPaid: number
  ) => {
    const safeTotal = Math.max(0, Number(updatedTotal.toFixed(2)));
    const safePaid = Math.min(
      safeTotal,
      Math.max(0, Number(updatedPaid.toFixed(2)))
    );

    setIsMutating(true);
    setApiError(null);
    try {
      const updated = await updateTransaction(txId, {
        totalAmount: safeTotal,
        paidAmount: safePaid,
        needsReview: false,
      });
      setTransactions((prev) =>
        prev.map((tx) => (tx.id === txId ? updated : tx))
      );
      await refreshSummaryOnly();

      showToast(
        lang === 'bm'
          ? 'Rekod disahkan dan amaran Perlu Semak selesai.'
          : 'Record verified and Needs Review flag cleared.',
        'sage'
      );
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const editTransaction = async (
    txId: string,
    patch: { items?: { skuId: string; quantity: number; unitPrice: number }[]; paymentStatus?: string; totalAmount?: number }
  ) => {
    setIsMutating(true);
    setApiError(null);
    try {
      const updated = await updateTransaction(txId, patch);
      setTransactions((prev) =>
        prev.map((tx) => (tx.id === txId ? updated : tx))
      );
      await refreshSummaryOnly();
      showToast(
        lang === 'bm' ? 'Rekod dikemaskini.' : 'Record updated.',
        'sage'
      );
      return updated;
    } catch (err) {
      reportError(err);
      throw err;
    } finally {
      setIsMutating(false);
    }
  };

  const removeTransaction = async (txId: string) => {
    setIsMutating(true);
    setApiError(null);
    try {
      await deleteTransaction(txId);
      setTransactions((prev) => prev.filter((tx) => tx.id !== txId));
      await refreshSummaryOnly();
      showToast(
        lang === 'bm' ? 'Rekod dipadam.' : 'Transaction deleted.',
        'amber'
      );
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const saveOrderDraft = async (messageId: string, draft: OrderDraft) => {
    setIsMutating(true);
    setApiError(null);
    try {
      const result = await saveTransactions({ kind: 'order', draft });
      const createdList: Transaction[] = Array.isArray(result?.transactions)
        ? result.transactions
        : [];
      if (createdList.length > 0) {
        setTransactions((prev) => [...createdList, ...prev]);
      }
      await refreshSummaryOnly();

      const savedTx = createdList[0];
      const finalPaid = savedTx ? savedTx.paidAmount : draft.paidAmount;
      const finalTotal = savedTx
        ? savedTx.totalAmount
        : draft.items.reduce(
            (s, it) => s + Number(it.quantity) * Number(it.unitPrice),
            0
          );

      setChatMessages((prev) =>
        prev.map((m) =>
          m.id === messageId && m.orderDraft
            ? {
                ...m,
                orderDraft: {
                  ...draft,
                  paidAmount: finalPaid,
                  status: 'saved',
                },
              }
            : m
        )
      );

      showToast(
        lang === 'bm'
          ? `Tempahan ${draft.customer} (RM ${Number(finalTotal).toFixed(2)}) disimpan ke Buku Tunai!`
          : `Saved ${draft.customer} (RM ${Number(finalTotal).toFixed(2)}) to Cash Book!`
      );
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const saveCsvBatchDraft = async (
    messageId: string,
    rows: CsvBatchOrderRow[]
  ) => {
    const selected = rows.filter((r) => r.included && r.items.length > 0);
    if (selected.length === 0) return;

    setIsMutating(true);
    setApiError(null);
    try {
      const result = await saveTransactions({
        kind: 'csv_batch',
        rows: selected,
      });
      const created: Transaction[] = Array.isArray(result?.transactions)
        ? result.transactions
        : [];
      if (created.length > 0) {
        setTransactions((prev) => [...created, ...prev]);
      }
      await refreshSummaryOnly();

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
          ? `${created.length} tempahan CSV disimpan ke Buku Tunai!`
          : `Imported ${created.length} verified CSV orders to Cash Book!`
      );
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
  };

  const saveReceiptDraft = async (messageId: string, draft: ReceiptDraft) => {
    setIsMutating(true);
    setApiError(null);
    try {
      const result = await saveTransactions({ kind: 'receipt', draft });
      const created: Transaction[] = Array.isArray(result?.transactions)
        ? result.transactions
        : [];
      if (created.length > 0) {
        setTransactions((prev) => [...created, ...prev]);
      }
      await refreshSummaryOnly();

      const total = created[0]
        ? created[0].totalAmount
        : draft.lineItems.reduce((s, li) => s + Number(li.amount || 0), 0);

      setChatMessages((prev) =>
        prev.map((m) =>
          m.id === messageId && m.receiptDraft
            ? { ...m, receiptDraft: { ...draft, status: 'saved' } }
            : m
        )
      );

      showToast(
        lang === 'bm'
          ? `Resit Kos Inventori ${draft.receiptId} (RM ${Number(total).toFixed(2)}) disimpan ke Buku Tunai!`
          : `Saved Inventory Cost Receipt ${draft.receiptId} (RM ${Number(total).toFixed(2)}) to Cash Book!`
      );
    } catch (err) {
      reportError(err);
    } finally {
      setIsMutating(false);
    }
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

  const sendChatTextOrOrder = async (rawText: string) => {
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

    const isLikelyQuestion =
      /\?|^(what|which|who|how|berapa|siapa|apa|mana|怎么|多少|谁|什么|哪些)/i.test(
        trimmed
      ) ||
      /(tekun|bsn|lhdn|form b|margin|profit|bake|prep|restock|stock|inventory|inventori|stok|bekalan|unpaid|belum bayar|document|dokumen|利润|贷款|报税|烤|库存|补货)/i.test(
        trimmed
      );

    setChatMessages((prev) => [...prev, userMsg]);
    setIsChatBusy(true);
    setApiError(null);

    try {
      if (isLikelyQuestion) {
        const isChinese = /[\u4e00-\u9fff]/.test(trimmed);
        const isBm =
          !isChinese &&
          (lang === 'bm' ||
            /\b(berapa|siapa|belum|bayar|untung|bakar|beli|esok|jumaat|resipi|dokumen|pinjaman|lah|kan|je|nak|kena|aku|saya)\b/i.test(
              trimmed.toLowerCase()
            ));
        const queryLang = isChinese ? 'zh' : isBm ? 'bm' : 'en';
        const answer = await askBusinessAssistant(trimmed, queryLang);
        const aiReply: ChatMessage = {
          id: `a-${uid + 1}`,
          sender: 'ai',
          timestamp: ts,
          kind: 'text',
          text: answer.text,
          citations: answer.citations || null,
          includeDisclaimer: Boolean(answer.includeDisclaimer),
        };
        setChatMessages((prev) => [...prev, aiReply]);
      } else {
        const parsedOrder = await uploadChat({ rawText: trimmed });
        const aiCard: ChatMessage = {
          id: `a-${uid + 1}`,
          sender: 'ai',
          timestamp: ts,
          kind: 'order_card',
          orderDraft: parsedOrder as OrderDraft,
        };
        setChatMessages((prev) => [...prev, aiCard]);
      }
    } catch (err) {
      const errMsg = reportError(err);
      const errReply: ChatMessage = {
        id: `a-err-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'text',
        text: `Error: ${errMsg}`,
      };
      setChatMessages((prev) => [...prev, errReply]);
    } finally {
      setIsChatBusy(false);
    }
  };

  const uploadWhatsAppScreenshot = async (
    imageFile?: File,
    customText?: string
  ) => {
    if (!imageFile && (!customText || !customText.trim())) {
      reportError(
        new Error('Please select a WhatsApp screenshot image or enter order text.')
      );
      return;
    }

    const ts = formatClock();
    const uid = Date.now();
    const previewUrl = imageFile ? URL.createObjectURL(imageFile) : null;

    const userMsg: ChatMessage = {
      id: `wa-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'whatsapp_screenshot',
      imageUrl: previewUrl,
      text: customText || null,
      caption: imageFile ? imageFile.name : 'WhatsApp Screenshot Uploaded',
    };

    setChatMessages((prev) => [...prev, userMsg]);
    setIsChatBusy(true);
    setApiError(null);

    try {
      const parsed = await uploadChat({
        rawText: customText,
        proofImage: imageFile,
      });
      const aiMsg: ChatMessage = {
        id: `wa-card-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'order_card',
        orderDraft: parsed as OrderDraft,
      };
      setChatMessages((prev) => [...prev, aiMsg]);
    } catch (err) {
      const errMsg = reportError(err);
      const errReply: ChatMessage = {
        id: `wa-err-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'text',
        text: `Error: ${errMsg}`,
      };
      setChatMessages((prev) => [...prev, errReply]);
    } finally {
      setIsChatBusy(false);
    }
  };

  const importCsvFile = async (file?: File) => {
    if (!file) {
      reportError(new Error('Please choose a .csv file to upload.'));
      return;
    }

    const ts = formatClock();
    const uid = Date.now();

    const userMsg: ChatMessage = {
      id: `csv-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'csv_upload',
      caption: file.name,
      text: 'Uploading CSV batch to backend...',
    };

    setChatMessages((prev) => [...prev, userMsg]);
    setIsChatBusy(true);
    setApiError(null);

    try {
      const batchDraft = await importCsv(file);
      const rows = Array.isArray(batchDraft?.rows) ? batchDraft.rows : [];
      if (rows.length === 0) {
        throw new Error('No valid order rows were found in that CSV file.');
      }

      const aiMsg: ChatMessage = {
        id: `csv-card-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'csv_batch_card',
        csvBatchDraft: {
          fileName: batchDraft.fileName || file.name,
          rows: rows as CsvBatchOrderRow[],
          status: 'pending',
        },
      };
      setChatMessages((prev) => [...prev, aiMsg]);
    } catch (err) {
      const errMsg = reportError(err);
      const errReply: ChatMessage = {
        id: `csv-err-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'text',
        text: `Error: ${errMsg}`,
      };
      setChatMessages((prev) => [...prev, errReply]);
    } finally {
      setIsChatBusy(false);
    }
  };

  const uploadReceiptPhoto = async (imageFile?: File, fileName?: string) => {
    if (!imageFile) {
      reportError(new Error('Please choose a receipt image or PDF to upload.'));
      return;
    }

    const ts = formatClock();
    const uid = Date.now();
    const previewUrl =
      imageFile.type === 'application/pdf'
        ? null
        : URL.createObjectURL(imageFile);

    const userMsg: ChatMessage = {
      id: `rcpt-${uid}`,
      sender: 'user',
      timestamp: ts,
      kind: 'receipt_photo',
      imageUrl: previewUrl,
      caption: fileName || imageFile.name,
    };

    setChatMessages((prev) => [...prev, userMsg]);
    setIsChatBusy(true);
    setApiError(null);

    try {
      const draft = await uploadReceipt(imageFile, fileName || imageFile.name);
      const aiMsg: ChatMessage = {
        id: `rcpt-card-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'receipt_card',
        receiptDraft: draft as ReceiptDraft,
      };
      setChatMessages((prev) => [...prev, aiMsg]);
    } catch (err) {
      const errMsg = reportError(err);
      const errReply: ChatMessage = {
        id: `rcpt-err-${uid + 1}`,
        sender: 'ai',
        timestamp: ts,
        kind: 'text',
        text: `Error: ${errMsg}`,
      };
      setChatMessages((prev) => [...prev, errReply]);
    } finally {
      setIsChatBusy(false);
    }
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
        inventoryData,
        stockItems: inventoryData?.stockItems ?? [],
        skuMargins,
        sellerProfile,
        setSellerProfile,
        chatMessages,
        exportModalOpen,
        setExportModalOpen,
        isLoadingData,
        isMutating,
        isChatBusy,
        apiError,
        clearApiError,
        refreshWorkspace,
        markOrderPaid,
        setOrderFulfillment,
        undoLastMarkPaid,
        resolveReviewFlag,
        removeTransaction,
        editTransaction,
        saveOrderDraft,
        saveCsvBatchDraft,
        saveReceiptDraft,
        cancelChatDraft,
        sendChatTextOrOrder,
        uploadWhatsAppScreenshot,
        importCsvFile,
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
