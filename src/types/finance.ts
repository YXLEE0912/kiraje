export type TabKey = 'dashboard' | 'chat' | 'ledger';
export type ThemeMode = 'light' | 'dark';
export type PaymentStatus = 'paid' | 'partial' | 'unpaid';
export type FulfillmentStatus = 'pending' | 'completed';
export type ExpenseCategory =
  | 'Inventory'
  | 'Inventory Cost'
  | 'Ingredients'
  | 'Packaging'
  | 'Utilities';

export interface OrderLineItem {
  skuId: string;
  name: string;
  quantity: number;
  unitPrice: number;
  lineTotal?: number | null;
}

export interface ReceiptLineItem {
  name: string;
  amount: number;
  stockItemId?: string | null;
  quantity?: number | null;
  unitPrice?: number | null;
}

export interface Transaction {
  id: string;
  month: string;
  date: string;
  type: 'sale' | 'expense';
  counterparty: string;
  phone?: string | null;
  pickupSlot?: string | null;
  pickupDate?: string | null;
  isUpcomingPickup?: boolean;
  paymentMethod?: string | null;
  items?: OrderLineItem[] | null;
  itemSummary: string;
  totalAmount: number;
  paidAmount: number;
  paymentStatus: PaymentStatus;
  fulfillmentStatus?: FulfillmentStatus | null; // sales only; null for expenses
  expenseCategory?: ExpenseCategory | null;
  pendingDays?: number | null;
  needsReview: boolean;
  reviewReason?: string | null;
  reviewReasons?: string[];
  mathVerified?: boolean;
  inputSource:
    | 'whatsapp_screenshot'
    | 'whatsapp_text'
    | 'csv_import'
    | 'receipt_ocr'
    | 'whatsapp_bot'
    | 'manual';
  inputMethodLabel: string;
  rawProofText?: string | null;
  proofImage?: string | null;
  receiptId?: string | null;
  receiptImage?: string | null;
  lineItems?: ReceiptLineItem[] | null;
  trustCheckSummary: string;
  duplicateCheckPassed: boolean;
  createdAt?: string | null;
  paidAt?: string | null;
}

export interface OrderDraft {
  customer: string;
  pickupSlot: string;
  pickupDate?: string | null;
  paymentStatus: PaymentStatus;
  paidAmount: number;
  inputSource:
    | 'whatsapp_screenshot'
    | 'whatsapp_text'
    | 'csv_import'
    | 'whatsapp_bot'
    | 'manual';
  rawProofText: string;
  proofImage?: string | null;
  detectedCue?: string | null;
  cuePhrase?: string | null;
  items: OrderLineItem[];
  total?: number | null;
  needsReview?: boolean;
  reviewReasons?: string[];
  mathVerified?: boolean;
  fulfillmentStatus?: FulfillmentStatus; // "completed" = walk-in already fulfilled
  status: 'pending' | 'saved' | 'cancelled';
}

export interface CsvBatchOrderRow {
  id: string;
  customer: string;
  pickupSlot: string;
  pickupDate?: string | null;
  paymentMethod: string;
  paymentStatus: PaymentStatus;
  paidAmount: number;
  items: OrderLineItem[];
  rawProofText: string;
  proofLink?: string | null;
  included: boolean;
  total?: number | null;
  needsReview?: boolean;
  reviewReasons?: string[];
  fulfillmentStatus?: FulfillmentStatus;
}

export interface CsvBatchDraft {
  fileName: string;
  rows: CsvBatchOrderRow[];
  status: 'pending' | 'saved' | 'cancelled';
}

export interface ReceiptDraft {
  receiptId: string;
  receiptNo?: string | null;
  storeName: string;
  date: string;
  suggestedDate?: string | null;
  category: ExpenseCategory;
  imageUrl?: string | null;
  lineItems: ReceiptLineItem[];
  total?: number | null;
  computedTotal?: number | null;
  needsReview?: boolean;
  reviewReasons?: string[];
  mathVerified?: boolean;
  status: 'pending' | 'saved' | 'cancelled';
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'ai';
  timestamp: string;
  kind:
    | 'text'
    | 'whatsapp_screenshot'
    | 'receipt_photo'
    | 'csv_upload'
    | 'order_card'
    | 'csv_batch_card'
    | 'receipt_card';
  text?: string | null;
  imageUrl?: string | null;
  caption?: string | null;
  orderDraft?: OrderDraft;
  csvBatchDraft?: CsvBatchDraft;
  receiptDraft?: ReceiptDraft;
  citations?: { label: string; url: string }[] | null;
  includeDisclaimer?: boolean;
}

export interface SellerProfile {
  businessName: string;
  ownerAlias: string;
  ssmNumber: string;
  location: string;
  duitNowId: string;
  bankName: string;
  reportPeriodMonthly: string;
  reportPeriodAnnual: string;
  reportPeriodWeekly?: string | null;
}

export interface ExpenseBreakdownItem {
  category: ExpenseCategory;
  amount: number;
  pct: number;
}

export interface DashboardSummary {
  moneyCollected: number;
  outstanding: number;
  recordedExpenses: number;
  cashAfterExpenses: number;
  unpaidOrders: Transaction[];
  unpaidCount: number;
  needsReviewCount: number;
  salesCount: number;
  expensesCount: number;
  totalCount: number;
  expenseBreakdown: ExpenseBreakdownItem[];
}

export interface StockSummaryItem {
  stockItemId: string;
  name: string;
  stockQty: number;
  reorderAt: number;
  estimatedCost: number;
  lowStock: boolean;
}

export interface PrepQueueItem {
  skuId: string;
  name: string;
  quantity: number;
  slots?: string[];
}

export interface ShoppingListItem {
  key: string;
  label: string;
  unit: string;
  required: number;
  inPantry: number;
  deficit: number;
  needsShopping: boolean;
}

export interface PrepAndShoppingList {
  activeOrdersCount: number;
  bakeQueue: PrepQueueItem[];
  shoppingList: ShoppingListItem[];
  shoppingAlertsCount: number;
}

export interface InventorySummary {
  stockItems: StockSummaryItem[];
  lowStock: StockSummaryItem[];
  totalStockValue: number;
  bakeQueue?: PrepQueueItem[];
  shoppingList?: ShoppingListItem[];
}

export interface SkuMargin {
  skuId: string;
  name: string;
  baseName: string;
  size: string;
  group: 'jar' | 'soft';
  unitPrice: number;
  estimatedCost: number;
  grossProfit: number;
  marginPct: number;
  stockItemId?: string | null;
}

export interface SummaryResponse {
  dashboard: DashboardSummary;
  prep: PrepAndShoppingList;
  inventory?: InventorySummary | null;
  margins: SkuMargin[];
}

export interface BootstrapResponse {
  transactions: Transaction[];
  sellerProfile: SellerProfile;
  cookieCatalog?: SkuMargin[];
  stockItems?: StockSummaryItem[];
  summary: SummaryResponse;
}
