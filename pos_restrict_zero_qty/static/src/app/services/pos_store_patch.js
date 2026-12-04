import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { patch } from "@web/core/utils/patch";
import {
    ZERO_QTY_EPSILON,
    formatZeroQty,
    getVariantIds,
    getZeroQtyAvailable,
    getZeroQtyOrdered,
    isZeroQtyTracked,
    refreshZeroQtyStock,
    setZeroQtyStockFetcher,
} from "@pos_restrict_zero_qty/app/utils/zero_qty_stock";

function outOfStockMessage(product) {
    return _t("%s is out of stock and cannot be sold.", product.display_name);
}

patch(PosStore.prototype, {
    async setup() {
        setZeroQtyStockFetcher((ids) =>
            this.data.call("pos.config", "get_zero_qty_stock", [this.config.id, ids])
        );
        return await super.setup(...arguments);
    },

    isZeroQtyRestricted(order = this.getOrder()) {
        return Boolean(this.config?.restrict_zero_qty) && !order?.preset_id?.is_return;
    },

    /**
     * Whether `qty` more of `product` (a product.product, or a product.template
     * whose variant is not chosen yet) fits in what is left in stock.
     * Shows an alert and returns false when it does not.
     */
    zeroQtyCanAdd(order, product, qty) {
        const available = getZeroQtyAvailable(product);
        if (available === undefined) {
            // Not known (e.g. offline): don't block, the check before payment retries.
            return true;
        }
        if (available <= ZERO_QTY_EPSILON) {
            this.dialog.add(AlertDialog, {
                title: _t("Out of Stock"),
                body: outOfStockMessage(product),
            });
            return false;
        }
        const isTemplate = !product.product_tmpl_id;
        const ordered = getZeroQtyOrdered(order, (line) =>
            isTemplate
                ? line.product_id.product_tmpl_id?.id === product.id
                : line.product_id.id === product.id
        );
        if (ordered + qty - available > ZERO_QTY_EPSILON) {
            this.dialog.add(AlertDialog, {
                title: _t("Not enough stock"),
                body: _t(
                    "Only %(available)s of %(product)s left in stock (%(ordered)s already on this order).",
                    {
                        available: formatZeroQty(available),
                        product: product.display_name,
                        ordered: formatZeroQty(ordered),
                    }
                ),
            });
            return false;
        }
        return true;
    },

    async addLineToOrder(vals, order, opts = {}, configure = true) {
        if (!this.isZeroQtyRestricted(order) || (vals.qty !== undefined && vals.qty <= 0)) {
            return await super.addLineToOrder(...arguments);
        }

        let template = vals.product_tmpl_id;
        if (typeof template === "number") {
            template = this.data.models["product.template"].get(template);
        }
        let target = vals.product_id || template;
        if (!vals.product_id && template?.product_variant_ids?.length === 1) {
            target = template.product_variant_ids[0];
        }

        // 1. Before anything (configurator, lots, scale...): refuse a product
        //    that is already sold out.
        if (target && isZeroQtyTracked(target)) {
            if (getZeroQtyAvailable(target) === undefined) {
                try {
                    await refreshZeroQtyStock(getVariantIds(template || target));
                } catch {
                    // Offline: decide on what is known.
                }
            }
            if (!this.zeroQtyCanAdd(order, target, vals.qty ?? 1)) {
                return;
            }
        }

        const before = {};
        for (const line of order.lines) {
            if (line.qty > 0 && line.product_id) {
                before[line.product_id.id] = (before[line.product_id.id] || 0) + line.qty;
            }
        }

        const line = await super.addLineToOrder(...arguments);

        // 2. After: the variant picked in the configurator, or a weight from the
        //    scale, may still exceed the stock. Take the excess back off.
        const product = line?.product_id;
        if (!product || !isZeroQtyTracked(product) || !(line.qty > 0)) {
            return line;
        }
        const available = getZeroQtyAvailable(product);
        if (available === undefined) {
            return line;
        }
        const after = getZeroQtyOrdered(order, (l) => l.product_id.id === product.id);
        const excess = after - Math.max(available, 0);
        if (excess <= ZERO_QTY_EPSILON) {
            return line;
        }
        const added = Math.max(after - (before[product.id] || 0), 0);
        const newQty = line.qty - Math.min(excess, added);
        if (newQty <= ZERO_QTY_EPSILON) {
            order.removeOrderline(line);
        } else {
            line.setQuantity(newQty);
        }
        this.dialog.add(AlertDialog, {
            title: available <= ZERO_QTY_EPSILON ? _t("Out of Stock") : _t("Not enough stock"),
            body:
                available <= ZERO_QTY_EPSILON
                    ? outOfStockMessage(product)
                    : _t("Only %(available)s of %(product)s left in stock.", {
                          available: formatZeroQty(available),
                          product: product.display_name,
                      }),
        });
        return newQty <= ZERO_QTY_EPSILON ? undefined : line;
    },

    /**
     * Re-read the stock of every product on the order from the server and
     * check that the order does not sell more than what is left.
     * Shows an alert listing the problems and returns false if it does.
     */
    async zeroQtyCheckOrder(order) {
        if (!order || !this.isZeroQtyRestricted(order)) {
            return true;
        }
        const productIds = [
            ...new Set(
                order.lines
                    .filter((line) => line.qty > 0 && isZeroQtyTracked(line.product_id))
                    .map((line) => line.product_id.id)
            ),
        ];
        if (!productIds.length) {
            return true;
        }
        try {
            await refreshZeroQtyStock(productIds);
        } catch {
            // Offline: check against the last known quantities.
        }

        const problems = [];
        for (const productId of productIds) {
            const product = this.data.models["product.product"].get(productId);
            const available = getZeroQtyAvailable(product);
            if (available === undefined) {
                continue;
            }
            const ordered = getZeroQtyOrdered(order, (line) => line.product_id.id === productId);
            if (ordered - available > ZERO_QTY_EPSILON) {
                problems.push(
                    available <= ZERO_QTY_EPSILON
                        ? _t("• %s: out of stock", product.display_name)
                        : _t("• %(product)s: %(ordered)s ordered, only %(available)s available", {
                              product: product.display_name,
                              ordered: formatZeroQty(ordered),
                              available: formatZeroQty(available),
                          })
                );
            }
        }
        if (problems.length) {
            this.dialog.add(AlertDialog, {
                title: _t("Not enough stock"),
                body:
                    _t("Remove these products or lower their quantity before payment:") +
                    "\n\n" +
                    problems.join("\n"),
            });
            return false;
        }
        return true;
    },

    async pay() {
        if (!(await this.zeroQtyCheckOrder(this.getOrder()))) {
            return;
        }
        return await super.pay(...arguments);
    },

    postSyncAllOrders(orders) {
        super.postSyncAllOrders(...arguments);
        if (!this.config?.restrict_zero_qty || !orders?.length) {
            return;
        }
        // Paid orders now count against the stock on the server: refresh the
        // products they sold so the grid shows the new quantities.
        const productIds = new Set();
        for (const order of orders) {
            for (const line of order.lines || []) {
                if (line.product_id && isZeroQtyTracked(line.product_id)) {
                    getVariantIds(line.product_id.product_tmpl_id).forEach((id) =>
                        productIds.add(id)
                    );
                }
            }
        }
        refreshZeroQtyStock([...productIds]).catch(() => {});
    },
});
