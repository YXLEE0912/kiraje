// Service abstraction layer — swap mock implementations here with FastAPI + SQLite + ILMU API endpoints

import {
  COOKIE_CATALOG,
  HISTORICAL_YTD_2026,
  INGREDIENT_PANTRY_META,
  INITIAL_CHAT_MESSAGES,
  INITIAL_TRANSACTIONS,
  NON_ADVISORY_DISCLAIMER,
  RECEIPT_INGREDIENTS_IMG,
  RECEIPT_PACKAGING_IMG,
  SELLER_PROFILE,
  WHATSAPP_SCREENSHOT_IMG,
} from '../mocks/mockData.js';

export function getInitialState() {
  return {
    transactions: INITIAL_TRANSACTIONS.map((tx) => ({ ...tx })),
    chatMessages: INITIAL_CHAT_MESSAGES.map((m) => ({ ...m })),
    sellerProfile: { ...SELLER_PROFILE },
    cookieCatalog: COOKIE_CATALOG,
    historicalYtd: HISTORICAL_YTD_2026,
  };
}

export function computeDashboardSummary(transactions) {
  const sales = transactions.filter((t) => t.type === 'sale');
  const expenses = transactions.filter((t) => t.type === 'expense');

  const moneyCollected = sales.reduce((sum, s) => sum + Number(s.paidAmount || 0), 0);
  const outstanding = sales.reduce(
    (sum, s) => sum + Math.max(0, Number(s.totalAmount || 0) - Number(s.paidAmount || 0)),
    0
  );
  const recordedExpenses = expenses.reduce((sum, e) => sum + Number(e.totalAmount || 0), 0);
  const cashAfterExpenses = moneyCollected - recordedExpenses;
  const unpaidOrders = sales.filter(
    (s) => Number(s.totalAmount || 0) - Number(s.paidAmount || 0) > 0.005
  );
  const needsReviewCount = transactions.filter((t) => t.needsReview).length;

  const expenseBreakdown = ['Inventory Cost', 'Packaging', 'Utilities'].map((cat) => {
    const amount = expenses
      .filter((e) => e.expenseCategory === cat)
      .reduce((sum, e) => sum + Number(e.totalAmount || 0), 0);
    return {
      category: cat,
      amount,
      pct: recordedExpenses > 0 ? Math.round((amount / recordedExpenses) * 100) : 0,
    };
  });

  return {
    moneyCollected,
    outstanding,
    recordedExpenses,
    cashAfterExpenses,
    unpaidOrders,
    unpaidCount: unpaidOrders.length,
    needsReviewCount,
    salesCount: sales.length,
    expensesCount: expenses.length,
    totalCount: transactions.length,
    expenseBreakdown,
  };
}

export function computePrepAndShoppingList(transactions) {
  const activeOrders = transactions.filter(
    (t) => t.type === 'sale' && t.isUpcomingPickup && Array.isArray(t.items)
  );

  const skuTotalsMap = new Map();
  const ingredientTotals = {};

  for (const order of activeOrders) {
    for (const line of order.items) {
      const catalogMatch =
        COOKIE_CATALOG.find((c) => c.skuId === line.skuId) ||
        COOKIE_CATALOG.find((c) => c.name.toLowerCase() === (line.name || '').toLowerCase());

      const key = catalogMatch ? catalogMatch.skuId : line.name;
      const existing = skuTotalsMap.get(key) || {
        skuId: key,
        name: catalogMatch ? catalogMatch.name : line.name,
        quantity: 0,
        slots: new Set(),
      };
      existing.quantity += Number(line.quantity || 0);
      if (order.pickupSlot) existing.slots.add(order.pickupSlot);
      skuTotalsMap.set(key, existing);

      if (catalogMatch && catalogMatch.ingredients) {
        for (const [ingKey, perUnitQty] of Object.entries(catalogMatch.ingredients)) {
          ingredientTotals[ingKey] =
            (ingredientTotals[ingKey] || 0) + perUnitQty * Number(line.quantity || 0);
        }
      }
    }
  }

  const bakeQueue = Array.from(skuTotalsMap.values())
    .map((item) => ({
      ...item,
      slots: Array.from(item.slots),
    }))
    .sort((a, b) => b.quantity - a.quantity);

  const shoppingList = Object.entries(ingredientTotals)
    .map(([ingKey, required]) => {
      const meta = INGREDIENT_PANTRY_META[ingKey] || {
        label: ingKey,
        unit: 'g',
        inPantry: 0,
      };
      const deficit = Math.max(0, required - meta.inPantry);
      return {
        key: ingKey,
        label: meta.label,
        unit: meta.unit,
        required: Math.round(required),
        inPantry: meta.inPantry,
        deficit: Math.round(deficit),
        needsShopping: deficit > 0,
      };
    })
    .sort((a, b) => Number(b.needsShopping) - Number(a.needsShopping) || b.deficit - a.deficit);

  return {
    activeOrdersCount: activeOrders.length,
    bakeQueue,
    shoppingList,
    shoppingAlertsCount: shoppingList.filter((i) => i.needsShopping).length,
  };
}

export function computeSkuMargins() {
  return COOKIE_CATALOG.map((sku) => {
    const grossProfit = Number((sku.unitPrice - sku.estimatedCost).toFixed(2));
    const marginPct = Math.round((grossProfit / sku.unitPrice) * 100);
    return {
      ...sku,
      grossProfit,
      marginPct,
    };
  });
}

// Match SKU from flexible Manglish / BM / English text fragments
function matchCatalogSku(fragment) {
  const lower = fragment.toLowerCase();
  const size = /\b(big|besar)\b/i.test(lower)
    ? 'Big'
    : /\b(med|medium|sederhana)\b/i.test(lower)
    ? 'Medium'
    : /\b(small|kecil|mini)\b/i.test(lower)
    ? 'Small'
    : null;

  if (/dubai|pistachio|kunafa/i.test(lower)) {
    return COOKIE_CATALOG.find((c) => c.skuId === 'dubai-chewy');
  }
  if (/double\s*choc|dbl\s*choc/i.test(lower)) {
    return COOKIE_CATALOG.find((c) => c.skuId === 'soft-double-choc');
  }
  if (/red\s*velvet/i.test(lower)) {
    return COOKIE_CATALOG.find((c) => c.skuId === 'soft-red-velvet');
  }
  if (/matcha/i.test(lower)) {
    return COOKIE_CATALOG.find((c) => c.skuId === 'soft-matcha');
  }
  if (/soft.*vanilla|vanilla.*soft/i.test(lower)) {
    return COOKIE_CATALOG.find((c) => c.skuId === 'soft-vanilla');
  }
  if (/biscoff/i.test(lower)) {
    const s = size || 'Big';
    return COOKIE_CATALOG.find((c) => c.baseName === 'Butter Biscoff Chip' && c.size === s);
  }
  if (/m\s*&\s*m|m&m|mnm/i.test(lower)) {
    const s = size || 'Medium';
    return COOKIE_CATALOG.find((c) => c.baseName === 'M&M Chocolate Chip' && c.size === s);
  }
  if (/vanilla/i.test(lower)) {
    if (!size) return COOKIE_CATALOG.find((c) => c.skuId === 'soft-vanilla');
    return COOKIE_CATALOG.find((c) => c.baseName === 'Vanilla Chip' && c.size === size);
  }
  if (/choc|chocolate/i.test(lower)) {
    const s = size || 'Big';
    return COOKIE_CATALOG.find((c) => c.baseName === 'Chocolate Chip' && c.size === s);
  }
  return null;
}

/**
 * Parse mixed BM / Manglish / English WhatsApp order messages
 * @param {string} rawText
 * @param {string | null} [proofImage]
 */
export function parseWhatsAppOrder(rawText, proofImage = null) {
  const text = (rawText || '').trim();
  const lower = text.toLowerCase();

  // Split by comma, newline, or "and" / "dan"
  const segments = text.split(/[,\n]+/).map((s) => s.trim()).filter(Boolean);
  const items = [];

  for (const seg of segments) {
    const sku = matchCatalogSku(seg);
    if (!sku) continue;

    // Look for explicit quantity patterns: ": 2", "- 3", "x2", "2x", "2 pcs"
    const qtyMatch =
      seg.match(/(?:x|×|:|-)\s*(\d+)\b/i) ||
      seg.match(/\b(\d+)\s*(?:x|×|tub|jar|pcs|ketul|balang|biji)?\b/i);
    const quantity = qtyMatch ? Math.max(1, parseInt(qtyMatch[1], 10)) : 1;

    const existing = items.find((i) => i.skuId === sku.skuId);
    if (existing) {
      existing.quantity += quantity;
    } else {
      items.push({
        skuId: sku.skuId,
        name: sku.name,
        quantity,
        unitPrice: sku.unitPrice,
      });
    }
  }

  // Fallback if image uploaded with no explicit text
  if (items.length === 0 && proofImage) {
    items.push(
      { skuId: 'choc-chip-big', name: 'Chocolate Chip [Big]', quantity: 2, unitPrice: 32.0 },
      { skuId: 'soft-double-choc', name: 'Double Chocolate Soft Cookie', quantity: 3, unitPrice: 6.0 }
    );
  }

  if (items.length === 0) return null;

  const computedTotal = items.reduce((s, i) => s + i.quantity * i.unitPrice, 0);

  // Detect payment status cues in Manglish/BM/English
  let paymentStatus = 'paid';
  let paidAmount = computedTotal;
  let detectedCue = 'Payment confirmation detected';

  if (/(jap i bayar|nanti bayar|belum bayar|unpaid|cod|pay on pickup|later pay|bayar nanti)/i.test(lower)) {
    paymentStatus = 'unpaid';
    paidAmount = 0;
    detectedCue = 'Detected "jap i bayar" / pending cue → Unpaid';
  } else if (/(deposit|separuh|half|partial|bayar rm\d+ dulu)/i.test(lower)) {
    paymentStatus = 'partial';
    const depMatch = text.match(/(?:deposit|bayar)\s*(?:rm\s?)?(\d+(?:\.\d{1,2})?)/i);
    paidAmount = depMatch ? Math.min(computedTotal, parseFloat(depMatch[1])) : Math.round(computedTotal * 0.5);
    detectedCue = `Partial deposit RM${paidAmount.toFixed(2)} detected`;
  } else if (/(dah bayar|paid|done transfer|settled|tng|duitnow)/i.test(lower)) {
    paymentStatus = 'paid';
    paidAmount = computedTotal;
    detectedCue = 'Paid confirmation detected';
  } else {
    paymentStatus = 'unpaid';
    paidAmount = 0;
    detectedCue = 'No payment proof attached → defaulted to Unpaid for safety';
  }

  const customerMatch = text.match(/\b(Customer\s+[A-Z0-9]+|(?:Kak|Sis|Abang|Puan|Encik)\s+[A-Za-z]+)/i);
  const customer = customerMatch ? customerMatch[1] : `Customer ${String.fromCharCode(71 + Math.floor(Math.random() * 12))}`;

  const pickupSlot = /3pm|petang|afternoon|3\s*-\s*6/i.test(lower)
    ? 'Friday 3PM–6PM'
    : 'Friday 12PM–3PM';

  return {
    customer,
    pickupSlot,
    paymentStatus,
    paidAmount,
    inputSource: proofImage ? 'whatsapp_screenshot' : 'whatsapp_text',
    rawProofText: text || 'Extracted from WhatsApp screenshot image',
    proofImage: proofImage || null,
    detectedCue,
    items,
    status: 'pending',
  };
}

// Parse Google Form CSV rows into structured order drafts
export function parseOrderCsv(csvText) {
  const lines = (csvText || '')
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length < 2) return [];

  const orders = [];
  for (let i = 1; i < lines.length; i++) {
    // Handle quoted CSV cells cleanly
    const cols = [];
    let current = '';
    let inQuotes = false;
    for (const ch of lines[i]) {
      if (ch === '"') {
        inQuotes = !inQuotes;
      } else if (ch === ',' && !inQuotes) {
        cols.push(current.trim());
        current = '';
      } else {
        current += ch;
      }
    }
    cols.push(current.trim());

    const [timestamp, alias, skuText, pickupSlot, paymentMethod, proofLink] = cols;
    if (!alias || !skuText) continue;

    const parsed = parseWhatsAppOrder(skuText, null);
    if (!parsed) continue;

    const isPaid =
      Boolean(proofLink && proofLink.length > 3) ||
      /(tng|duitnow|paid|transfer|qr)/i.test(paymentMethod || '');
    const isPending = /pending|unpaid|cod/i.test(paymentMethod || '');
    const total = parsed.items.reduce((s, it) => s + it.quantity * it.unitPrice, 0);

    orders.push({
      id: `csv-row-${i}-${Date.now()}`,
      customer: alias,
      pickupSlot: pickupSlot || 'Friday 12PM–3PM',
      paymentMethod: paymentMethod || 'TNG eWallet',
      paymentStatus: isPending ? 'unpaid' : isPaid ? 'paid' : 'unpaid',
      paidAmount: isPending ? 0 : isPaid ? total : 0,
      items: parsed.items,
      rawProofText: `${timestamp || 'CSV'} | ${alias} | ${skuText} | ${pickupSlot || ''} | ${paymentMethod || ''}`,
      proofLink: proofLink || '',
      included: true,
    });
  }
  return orders;
}

/**
 * @param {number} nextReceiptNumber
 * @param {string | null} [customImageUrl]
 * @param {string} [customFileName]
 */
export function buildReceiptDraft(nextReceiptNumber, customImageUrl = null, customFileName = '') {
  const receiptId = `#R-00${nextReceiptNumber}`;
  const isPackaging = /pack|kotak|tub|plastik/i.test(customFileName || '');

  if (isPackaging) {
    return {
      receiptId,
      storeName: 'Pasaraya Pembungkusan Segar',
      date: '30 Nov 2026',
      category: 'Packaging',
      imageUrl: customImageUrl || RECEIPT_PACKAGING_IMG,
      lineItems: [
        { name: 'Cookie Tubs 800ml (25pcs)', amount: 18.0 },
        { name: 'Kraft Window Pouches', amount: 9.5 },
        { name: 'Brand Logo Stickers', amount: 12.0 },
      ],
      status: 'pending',
    };
  }

  return {
    receiptId,
    storeName: 'Kedai Bahan Kek Sri Muda',
    date: '30 Nov 2026',
    category: 'Inventory Cost',
    imageUrl: customImageUrl || RECEIPT_INGREDIENTS_IMG,
    lineItems: [
      { name: 'Tepung Gandum (2kg)', amount: 8.5 },
      { name: 'Buttercup (250g)', amount: 12.0 },
      { name: 'Dark Chocolate Chips (100g)', amount: 15.0 },
    ],
    status: 'pending',
  };
}

export function formatMathFormula(items) {
  const parts = items.map((i) => `${i.quantity} × RM${Number(i.unitPrice).toFixed(2)}`);
  const total = items.reduce((s, i) => s + Number(i.quantity) * Number(i.unitPrice), 0);
  return `${parts.join(' + ')} = RM${total.toFixed(2)} ✓ Verified`;
}

// Adaptive language mirroring (Chinese, BM, Manglish, English) grounded in live ledger state
export function askBusinessAssistant(userQuery, transactions) {
  const q = (userQuery || '').trim();
  const lower = q.toLowerCase();

  const isChinese = /[\u4e00-\u9fff]/.test(q);
  const isBmOrManglish =
    !isChinese &&
    /\b(berapa|siapa|belum|bayar|untung|bakar|beli|esok|jumaat|resipi|margin|dokumen|pinjaman|lah|kan|je|nak|kena|aku|saya)\b/i.test(
      lower
    );

  const summary = computeDashboardSummary(transactions);
  const prep = computePrepAndShoppingList(transactions);
  const margins = computeSkuMargins().sort((a, b) => b.marginPct - a.marginPct);
  const topSku = margins[0];
  const topJar = margins.find((m) => m.group === 'jar');

  // 1. Prep & Restock / Supply List Query
  if (/(bake|prep|buy|shop|restock|stock|inventory|friday|ingredient|bakar|beli|stok|inventori|bekalan|esok|jumaat|烤|买|材料|库存|补货|星期五)/i.test(q)) {
    const queueLines = prep.bakeQueue
      .map((b) => `• ${b.name} × ${b.quantity}`)
      .join('\n');
    const buyLines = prep.shoppingList
      .filter((i) => i.needsShopping)
      .map((i) => `• ${i.label}: need ${i.required}${i.unit} (short ${i.deficit}${i.unit})`)
      .join('\n');

    if (isChinese) {
      return {
        text: `根据目前星期五取货的 ${prep.activeOrdersCount} 张订单，明天需要准备的清单如下：\n\n${queueLines}\n\n需要补货的库存提醒：\n${
          buyLines || '• 现有库存充足，暂时无需补货！'
        }`,
        includeDisclaimer: false,
      };
    }
    if (isBmOrManglish) {
      return {
        text: `Untuk kutipan Jumaat (${prep.activeOrdersCount} tempahan aktif), ini senarai penyediaan mengikut SKU:\n\n${queueLines}\n\nSenarai stok & bekalan yang perlu ditambah segera:\n${
          buyLines || '• Semua stok inventori mencukupi!'
        }`,
        includeDisclaimer: false,
      };
    }
    return {
      text: `For Friday’s pickup (${prep.activeOrdersCount} active orders), here is your auto-aggregated prep & restock list:\n\nPrep Queue:\n${queueLines}\n\nInventory / Stock Alerts (Low Stock):\n${
        buyLines || '• Current stock covers all active orders!'
      }`,
      includeDisclaimer: false,
    };
  }

  // 2. Profit Margin / Costing Query
  if (/(margin|profit|highest|cost|untung|mahal|murah|利润|成本|赚)/i.test(q)) {
    if (isChinese) {
      return {
        text: `利润率最高的产品是 **${topSku.name}**（售价 RM${topSku.unitPrice.toFixed(
          2
        )}，预估库存成本 RM${topSku.estimatedCost.toFixed(2)}，毛利率 **${
          topSku.marginPct
        }%**）。\n\n在大罐装系列中，**${topJar.name}** 表现最好：售价 RM${topJar.unitPrice.toFixed(
          2
        )} | 成本 RM${topJar.estimatedCost.toFixed(2)} | 毛利率 **${topJar.marginPct}%**（每件毛利 RM${topJar.grossProfit.toFixed(
          2
        )}）。`,
        includeDisclaimer: false,
      };
    }
    if (isBmOrManglish) {
      return {
        text: `SKU dengan margin paling tinggi ialah **${topSku.name}** (Harga RM${topSku.unitPrice.toFixed(
          2
        )} | Kos inventori RM${topSku.estimatedCost.toFixed(2)} | Margin **${
          topSku.marginPct
        }%**).\n\nUntuk kategori balang besar, **${topJar.name}** bagi pulangan paling mantap: RM${topJar.unitPrice.toFixed(
          2
        )} | Kos inventori RM${topJar.estimatedCost.toFixed(2)} | Margin **${topJar.marginPct}%** (+RM${topJar.grossProfit.toFixed(
          2
        )} seunit).`,
        includeDisclaimer: false,
      };
    }
    return {
      text: `Your highest-margin SKU is **${topSku.name}** (Price: RM${topSku.unitPrice.toFixed(
        2
      )} | Est. Inventory Cost: RM${topSku.estimatedCost.toFixed(2)} | Margin: **${
        topSku.marginPct
      }%**).\n\nAmong Big Jar SKUs, **${topJar.name}** leads at **${
        topJar.marginPct
      }%** margin (RM${topJar.unitPrice.toFixed(2)} price − RM${topJar.estimatedCost.toFixed(
        2
      )} inventory cost = RM${topJar.grossProfit.toFixed(2)} gross profit per unit).`,
      includeDisclaimer: false,
    };
  }

  // 3. Unpaid Customers Query
  if (/(unpaid|paid|owe|who|belum bayar|hutang|siapa|没付|欠|未付)/i.test(q)) {
    if (summary.unpaidOrders.length === 0) {
      return {
        text: isChinese
          ? '太棒了！目前所有顾客的订单都已付清，没有未结清款项。'
          : isBmOrManglish
          ? 'Semua tempahan pelanggan sudah dibayar penuh! Tiada baki tertunggak buat masa ini.'
          : 'Great news — every active customer order is fully paid! Outstanding balance is RM0.00.',
        includeDisclaimer: false,
      };
    }
    const listText = summary.unpaidOrders
      .map(
        (o) =>
          `• ${o.counterparty}: RM${(o.totalAmount - o.paidAmount).toFixed(2)} (${
            o.itemSummary
          })`
      )
      .join('\n');

    if (isChinese) {
      return {
        text: `目前共有 ${summary.unpaidOrders.length} 位顾客尚未付清（合计 RM${summary.outstanding.toFixed(
          2
        )}）：\n\n${listText}\n\n您可以回到 Dashboard 点击 WhatsApp Remind 发送礼貌提醒。`,
        includeDisclaimer: false,
      };
    }
    if (isBmOrManglish) {
      return {
        text: `Ada ${summary.unpaidOrders.length} pelanggan belum settle sepenuhnya (Jumlah RM${summary.outstanding.toFixed(
          2
        )}):\n\n${listText}\n\nBoleh tekan butang WhatsApp Remind di Dashboard untuk hantar peringatan sopan dengan maklumat DuitNow/TNG.`,
        includeDisclaimer: false,
      };
    }
    return {
      text: `You have ${summary.unpaidOrders.length} unpaid/partial customer orders totaling **RM${summary.outstanding.toFixed(
        2
      )}**:\n\n${listText}\n\nUse "WhatsApp Remind" on the Dashboard to send a polite reminder with your DuitNow/TNG details.`,
      includeDisclaimer: false,
    };
  }

  // 4. TEKUN / BSN / LHDN Form B Document Preparation Checklist (Non-Advisory!)
  if (/(tekun|bsn|aim|lhdn|form b|tax|loan|document|dokumen|pinjam|cukai|贷款|报税)/i.test(q)) {
    const netNow = summary.cashAfterExpenses.toFixed(2);
    if (isChinese) {
      return {
        text: `以下是马来西亚微型商家准备 **TEKUN / BSN 微型融资** 或 **LHDN Form B** 常见的业务文件清单（仅作文件整理参考）：\n\n1. **每月现金流与收据报告**（可在 Cash Book → Export Report 导出，本月净现金流 RM${netNow}）\n2. **年度业务损益表 (Annual Business P&L Summary)** 与库存成本收据索引表（#R-001 起）\n3. **SSM 商业注册证书**（有效副本）与业务银行月结单\n4. **业务运作照片**与设备报价单（如申请设备融资）`,
        citations: [
          { label: 'TEKUN Nasional Checklist', url: 'https://www.tekun.gov.my' },
          { label: 'LHDN Form B Guide', url: 'https://www.hasil.gov.my' },
        ],
        includeDisclaimer: true,
      };
    }
    if (isBmOrManglish) {
      return {
        text: `Untuk persediaan dokumen perniagaan (**TEKUN / BSN Mikro** atau **LHDN Borang B**), ini senarai semak asas daripada buku tunai perniagaan anda (Baki tunai bersih bulan ini: RM${netNow}):\n\n1. **Penyata Aliran Tunai Bulanan & Bukti Resit** (Eksport di tab Buku Tunai → Monthly Cash Flow & Receipt Report)\n2. **Ringkasan Untung Rugi Perniagaan Tahunan (Annual Business P&L)** bersama Indeks Resit Kos Inventori (#R-001 dsb.)\n3. **Sijil Pendaftaran SSM aktif** & penyata akaun bank perniagaan (3 bulan)\n4. **Gambar operasi perniagaan/produk** & sebut harga peralatan jika memohon pembiayaan`,
        citations: [
          { label: 'TEKUN Nasional Official', url: 'https://www.tekun.gov.my' },
          { label: 'BSN Mikro Financing', url: 'https://www.bsn.com.my' },
          { label: 'LHDN Official Portal', url: 'https://www.hasil.gov.my' },
        ],
        includeDisclaimer: true,
      };
    }
    return {
      text: `Here is a standard **business document preparation checklist** for micro-financing (TEKUN / BSN / AIM) and annual business filing (LHDN Form B), matched to your live Cash Book (Current Net Cash: RM${netNow}):\n\n1. **Monthly Cash Flow & Receipt Report** — Export from Cash Book with separated Cash Inflows, Unpaid Balances, and compressed inventory cost receipt proofs.\n2. **Annual Business P&L Summary** — Numbers-only Gross Business Sales minus Allowable Business Expenses + Receipt Index (#R-001 onwards).\n3. **Active SSM Business Registration** & 3-month business bank/eWallet statements.\n4. **Business Operation Photos & Equipment Quotation** (for micro-financing applications).`,
      citations: [
        { label: 'TEKUN Nasional', url: 'https://www.tekun.gov.my' },
        { label: 'BSN Mikro', url: 'https://www.bsn.com.my' },
        { label: 'LHDN (HASiL)', url: 'https://www.hasil.gov.my' },
      ],
      includeDisclaimer: true,
    };
  }

  // 5. General cash summary or fallback
  if (isChinese) {
    return {
      text: `本月账本摘要：已收款 **RM${summary.moneyCollected.toFixed(
        2
      )}**，未收款 **RM${summary.outstanding.toFixed(
        2
      )}**，已记录库存/包装支出 **RM${summary.recordedExpenses.toFixed(
        2
      )}**，净现金 **RM${summary.cashAfterExpenses.toFixed(
        2
      )}**。\n\n您可以直接粘贴顾客的 WhatsApp 下单文字、导入 Google Form CSV 或上传库存成本收据照片。`,
      includeDisclaimer: false,
    };
  }
  if (isBmOrManglish) {
    return {
      text: `Ringkasan tunai semasa: Wang Masuk **RM${summary.moneyCollected.toFixed(
        2
      )}**, Belum Bayar **RM${summary.outstanding.toFixed(
        2
      )}**, Belanja **RM${summary.recordedExpenses.toFixed(
        2
      )}**, Baki Tunai Bersih **RM${summary.cashAfterExpenses.toFixed(
        2
      )}**.\n\nAnda boleh terus tampal mesej WhatsApp order (contoh: "choc chip - big: 2, jap i bayar"), muat naik CSV Google Form, atau imbas resit kos inventori.`,
      includeDisclaimer: false,
    };
  }
  return {
    text: `Here is your live business cash snapshot: Money Collected **RM${summary.moneyCollected.toFixed(
      2
    )}**, Outstanding **RM${summary.outstanding.toFixed(
      2
    )}**, Recorded Expenses **RM${summary.recordedExpenses.toFixed(
      2
    )}**, Cash After Expenses **RM${summary.cashAfterExpenses.toFixed(
      2
    )}**.\n\nPaste a WhatsApp order message, import a Google Form CSV, upload an inventory cost receipt, or tap one of the starter prompts below.`,
    includeDisclaimer: false,
  };
}

export function generateCashBookCsv(transactions) {
  const header = [
    'Transaction ID',
    'Date',
    'Type',
    'Customer / Supplier',
    'Items / Description',
    'Category',
    'Total (RM)',
    'Paid (RM)',
    'Balance Due (RM)',
    'Status',
    'Receipt ID',
    'Input Method',
  ];

  const rows = transactions.map((t) => {
    const balance = t.type === 'sale' ? Math.max(0, t.totalAmount - t.paidAmount) : 0;
    return [
      t.id,
      t.date,
      t.type === 'sale' ? 'Sale' : 'Expense',
      t.counterparty,
      t.itemSummary,
      t.expenseCategory || 'Business Sales',
      Number(t.totalAmount).toFixed(2),
      Number(t.paidAmount).toFixed(2),
      balance.toFixed(2),
      t.needsReview ? 'Needs Review' : t.paymentStatus,
      t.receiptId || '',
      t.inputMethodLabel,
    ]
      .map((cell) => `"${String(cell).replace(/"/g, '""')}"`)
      .join(',');
  });

  return [header.join(','), ...rows].join('\n');
}

export const DEMO_WHATSAPP_SAMPLE = {
  imageUrl: WHATSAPP_SCREENSHOT_IMG,
  text: 'choc chip - big: 2, DOUBLE CHOCOLATE SOFT COOKIE - 3, total = RM82, jap i bayar',
};

export { NON_ADVISORY_DISCLAIMER };

