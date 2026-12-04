import { reactive } from "@odoo/owl";

/**
 * Sellable quantities of storable products, as computed by
 * `pos.config.get_zero_qty_stock()` on the server.
 *
 * Kept outside of the POS data models on purpose: those are cached in
 * IndexedDB and only re-read when a record's write_date changes, which a
 * stock move never touches, so a quantity loaded there would go stale.
 *
 * A product missing from these maps has simply not been fetched yet; it is
 * never treated as out of stock.
 */
export const zeroQtyStock = reactive({ products: {}, templates: {} });

// Quantities at or below this are considered sold out (float noise).
export const ZERO_QTY_EPSILON = 1e-6;

let fetcher = null;
const requested = new Set();
const queue = new Set();
let timer = null;

/** @param {(ids: number[]) => Promise<{products: Object, templates: Object}>} fn */
export function setZeroQtyStockFetcher(fn) {
    fetcher = fn;
}

function isVariant(product) {
    return Boolean(product.product_tmpl_id);
}

/** Whether stock is restricted for this product.product or product.template. */
export function isZeroQtyTracked(product) {
    if (!product) {
        return false;
    }
    const template = isVariant(product) ? product.product_tmpl_id : product;
    return Boolean(template?.is_storable);
}

/**
 * Sellable quantity of a product.product (or of all variants of a
 * product.template), or `undefined` when not known yet.
 * Pass a `useState` copy of `zeroQtyStock` as `state` to make a component
 * re-render when the quantity changes.
 */
export function getZeroQtyAvailable(product, state = zeroQtyStock) {
    if (!isZeroQtyTracked(product)) {
        return undefined;
    }
    const map = isVariant(product) ? state.products : state.templates;
    return map[product.id];
}

export function getVariantIds(product) {
    if (!product) {
        return [];
    }
    if (isVariant(product)) {
        return [product.id];
    }
    return (product.product_variant_ids || []).map((p) => p.id);
}

/**
 * Quantity of a product already on the order (refund lines are ignored).
 * @param {Object} order pos.order
 * @param {(line: Object) => boolean} match which lines to count
 * @param {Object[]} [excludeLines] lines left out of the sum
 */
export function getZeroQtyOrdered(order, match, excludeLines = []) {
    const excluded = new Set(excludeLines.filter(Boolean).map((line) => line.uuid));
    let total = 0;
    for (const line of order?.lines || []) {
        if (excluded.has(line.uuid)) {
            continue;
        }
        if (line.qty > 0 && line.product_id && match(line)) {
            total += line.qty;
        }
    }
    return total;
}

export function formatZeroQty(qty) {
    return String(Math.max(0, parseFloat((qty || 0).toFixed(3))));
}

/** Fetch the quantities of the given product.product ids from the server, now. */
export async function refreshZeroQtyStock(productIds) {
    const ids = [...new Set(productIds)].filter((id) => typeof id === "number");
    if (!ids.length) {
        return;
    }
    if (!fetcher) {
        throw new Error("POS stock fetcher not ready yet");
    }
    ids.forEach((id) => requested.add(id));
    const result = await fetcher(ids);
    Object.assign(zeroQtyStock.products, result?.products || {});
    Object.assign(zeroQtyStock.templates, result?.templates || {});
}

/**
 * Ask for the quantities of the given product.product ids, batched with the
 * other requests made in the same moment (e.g. every card of the product
 * grid). Ids already fetched, or being fetched, are skipped.
 */
export function requestZeroQtyStock(productIds) {
    for (const id of productIds) {
        if (typeof id === "number" && !requested.has(id)) {
            requested.add(id);
            queue.add(id);
        }
    }
    if (!queue.size || timer) {
        return;
    }
    timer = setTimeout(async () => {
        timer = null;
        const ids = [...queue];
        queue.clear();
        try {
            await refreshZeroQtyStock(ids);
        } catch {
            // Offline or not ready yet: allow a later retry.
            ids.forEach((id) => requested.delete(id));
        }
    }, 200);
}
