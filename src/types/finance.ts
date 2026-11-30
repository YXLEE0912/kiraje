export type TabKey = 'dashboard' | 'chat' | 'ledger';
export type ThemeMode = 'light' | 'dark';
export type PaymentStatus = 'paid' | 'partial' | 'unpaid';
export type ExpenseCategory = 'Ingredients' | 'Packaging' | 'Utilities';

export interface OrderLineItem {
  skuId: string;
  name: string;
  quantity: number;
  unitPrice: number;
}

export interface ReceiptLineItem {
  name: string;
  amount: number;
}

export interface Transaction {
  id: string;
  month: string;
  date: string;
  type: 'sale' | 'expense';
  counterparty: string;
  phone?: string;
  pickupSlot?: string;
  isUpcomingPickup?: boolean;
  paymentMethod?: string;
  items?: OrderLineItem[];
  itemSummary: string;
  totalAmount: number;
  paidAmount: number;
  paymentStatus: PaymentStatus;
  expenseCategory?: ExpenseCategory;
  pendingDays?: number;
  needsReview: boolean;
  reviewReason?: string;
  inputSource: 'whatsapp_screenshot' | 'whatsapp_text' | 'csv_import' | 'receipt_ocr';
  inputMethodLabel: string;
  rawProofText?: string;
  proofImage?: string | null;
  receiptId?: string;
  receiptImage?: string;
  lineItems?: ReceiptLineItem[];
  trustCheckSummary: string;
  duplicateCheckPassed: boolean;
}

export interface OrderDraft {
  customer: string;
  pickupSlot: string;
  paymentStatus: PaymentStatus;
  paidAmount: number;
  inputSource: 'whatsapp_screenshot' | 'whatsapp_text' | 'csv_import';
  rawProofText: string;
  proofImage?: string | null;
  detectedCue?: string;
  items: OrderLineItem[];
  status: 'pending' | 'saved' | 'cancelled';
}

export interface CsvBatchOrderRow {
  id: string;
  customer: string;
  pickupSlot: string;
  paymentMethod: string;
  paymentStatus: PaymentStatus;
  paidAmount: number;
  items: OrderLineItem[];
  rawProofText: string;
  proofLink?: string;
  included: boolean;
}

export interface CsvBatchDraft {
  fileName: string;
  rows: CsvBatchOrderRow[];
  status: 'pending' | 'saved' | 'cancelled';
}

export interface ReceiptDraft {
  receiptId: string;
  storeName: string;
  date: string;
  category: ExpenseCategory;
  imageUrl?: string;
  lineItems: ReceiptLineItem[];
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
  text?: string;
  imageUrl?: string;
  caption?: string;
  orderDraft?: OrderDraft;
  csvBatchDraft?: CsvBatchDraft;
  receiptDraft?: ReceiptDraft;
  citations?: { label: string; url: string }[];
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
}
