// Real FastAPI client — strict error handling with zero mock fallbacks

export const API_BASE_URL = (
  import.meta.env?.VITE_API_URL ||
  import.meta.env?.VITE_API_BASE_URL ||
  'http://localhost:8000'
).replace(/\/+$/, '');

export const NON_ADVISORY_DISCLAIMER =
  'KiraJe organizes your business cash book and receipts; please consult a financial institution, LHDN, or a licensed tax agent for official assessments.';

// Machine-readable backend detail codes -> readable text (en; context shows toasts in-language)
const ERROR_DETAIL_MESSAGES = {
  fulfillment_status_not_applicable_to_expenses:
    'Fulfillment status only applies to sales orders, not expenses.',
};

async function extractErrorMessage(response) {
  let err = {};
  try {
    err = await response.json();
  } catch {
    // Non-JSON error response
  }

  let detail = '';
  if (err && typeof err.detail === 'string') {
    detail = ERROR_DETAIL_MESSAGES[err.detail] || err.detail;
  } else if (err && Array.isArray(err.detail)) {
    detail = err.detail
      .map((item) => item?.msg || JSON.stringify(item))
      .join('; ');
  } else if (err && typeof err.message === 'string') {
    detail = err.message;
  }

  return detail || response.statusText || 'Backend request failed';
}

async function apiFetch(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch (networkErr) {
    const msg =
      networkErr instanceof Error && networkErr.message
        ? networkErr.message
        : 'Backend request failed';
    throw new Error(msg);
  }

  if (!response.ok) {
    const message = await extractErrorMessage(response);
    throw new Error(message);
  }

  return response;
}

export async function getBootstrap() {
  const response = await apiFetch('/api/bootstrap');
  return response.json();
}

export async function getTransactions(params = {}) {
  if (params.type === 'sale') {
    const qs = new URLSearchParams();
    if (params.month) qs.set('month', params.month);
    if (params.paymentStatus) qs.set('payment_status', params.paymentStatus);
    if (params.needsReview !== undefined)
      qs.set('needs_review', String(params.needsReview));
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const response = await apiFetch(`/api/orders${suffix}`);
    return response.json();
  }

  if (params.type === 'expense') {
    const qs = new URLSearchParams();
    if (params.month) qs.set('month', params.month);
    if (params.category) qs.set('category', params.category);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const response = await apiFetch(`/api/receipts${suffix}`);
    return response.json();
  }

  const bootstrap = await getBootstrap();
  return Array.isArray(bootstrap?.transactions) ? bootstrap.transactions : [];
}

export async function getDashboardSummary() {
  const response = await apiFetch('/api/summary');
  return response.json();
}

export async function getPrepList() {
  const summary = await getDashboardSummary();
  return {
    activeOrdersCount: summary?.prep?.activeOrdersCount ?? 0,
    bakeQueue: Array.isArray(summary?.prep?.bakeQueue)
      ? summary.prep.bakeQueue
      : [],
    shoppingList: Array.isArray(summary?.prep?.shoppingList)
      ? summary.prep.shoppingList
      : [],
    shoppingAlertsCount: summary?.prep?.shoppingAlertsCount ?? 0,
    inventory: summary?.inventory ?? {
      stockItems: [],
      lowStock: [],
      totalStockValue: 0,
    },
  };
}

export async function uploadChat({ rawText, proofImage } = {}) {
  const formData = new FormData();
  if (rawText && String(rawText).trim()) {
    formData.append('rawText', String(rawText).trim());
  }
  if (proofImage instanceof File) {
    formData.append('proofImage', proofImage);
  }

  const response = await apiFetch('/api/ingest/whatsapp', {
    method: 'POST',
    body: formData,
  });
  return response.json();
}

export async function uploadReceipt(imageFile, fileName = '') {
  if (!(imageFile instanceof File)) {
    throw new Error('Please select a receipt image or PDF file to upload.');
  }

  const formData = new FormData();
  formData.append('image', imageFile);
  if (fileName || imageFile.name) {
    formData.append('fileName', fileName || imageFile.name);
  }

  const response = await apiFetch('/api/ingest/receipt', {
    method: 'POST',
    body: formData,
  });
  return response.json();
}

export async function importCsv(file) {
  if (!(file instanceof File)) {
    throw new Error('Please select a CSV file to import.');
  }

  const formData = new FormData();
  formData.append('file', file);

  const response = await apiFetch('/api/ingest/csv', {
    method: 'POST',
    body: formData,
  });
  return response.json();
}

export async function saveTransactions(payload) {
  const response = await apiFetch('/api/transactions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return response.json();
}

export async function updateTransaction(txId, patch) {
  const response = await apiFetch(
    `/api/transactions/${encodeURIComponent(txId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }
  );
  return response.json();
}

export async function deleteTransaction(txId) {
  const response = await apiFetch(
    `/api/transactions/${encodeURIComponent(txId)}`,
    {
      method: 'DELETE',
    }
  );
  if (response.status === 204) {
    return null;
  }
  return response.json();
}

export async function askBusinessAssistant(question, language = 'en') {
  const response = await apiFetch('/api/assistant/query', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, language }),
  });
  return response.json();
}

export async function exportReport(format = 'csv', options = {}) {
  const { weekStart, period = 'weekly' } = options;
  const qs = new URLSearchParams();

  if (format === 'pdf') {
    qs.set('period', period);
    if (weekStart) qs.set('weekStart', weekStart);
    const response = await apiFetch(`/api/export/pdf?${qs.toString()}`);
    const blob = await response.blob();
    const disposition = response.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    return {
      blob,
      filename: match ? match[1] : 'kiraje-weekly-report.pdf',
    };
  }

  if (weekStart) qs.set('weekStart', weekStart);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  const response = await apiFetch(`/api/export/csv${suffix}`);
  const blob = await response.blob();
  const disposition = response.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/i);
  return {
    blob,
    filename: match ? match[1] : 'kiraje-weekly-cashbook.csv',
  };
}

export function formatMathFormula(items = []) {
  if (!Array.isArray(items) || items.length === 0) {
    return 'RM0.00';
  }
  const parts = items.map(
    (i) => `${i.quantity} × RM${Number(i.unitPrice).toFixed(2)}`
  );
  const total = items.reduce(
    (s, i) => s + Number(i.quantity) * Number(i.unitPrice),
    0
  );
  return `${parts.join(' + ')} = RM${total.toFixed(2)} ✓ Verified`;
}
