import { _t } from "@web/core/l10n/translation";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { patch } from "@web/core/utils/patch";
import {
    ZERO_QTY_EPSILON,
    formatZeroQty,
    getZeroQtyAvailable,
    getZeroQtyOrdered,
    isZeroQtyTracked,
} from "@pos_restrict_zero_qty/app/utils/zero_qty_stock";

// Line being merged into another one (see `merge` below). It is still on the
// order while the target line's quantity is raised, and must not be counted twice.
let mergingLine = null;

patch(PosOrderline.prototype, {
    merge(orderline) {
        mergingLine = orderline;
        try {
            return super.merge(...arguments);
        } finally {
            mergingLine = null;
        }
    },

    /**
     * Refuse to raise a line's quantity above the stock left (numpad, + button,
     * line merge). Lowering it is always allowed. The numpad shows the returned
     * payload in an alert, like the core's own refund quantity errors.
     */
    setQuantity(quantity, keep_price) {
        const order = this.order_id;
        if (
            order?.config?.restrict_zero_qty &&
            !order.preset_id?.is_return &&
            isZeroQtyTracked(this.product_id)
        ) {
            const quant =
                typeof quantity === "number" ? quantity : parseFloat("" + (quantity || 0));
            const available = getZeroQtyAvailable(this.product_id);
            if (available !== undefined && quant > 0 && quant > (this.qty || 0)) {
                const others = getZeroQtyOrdered(
                    order,
                    (line) => line.product_id.id === this.product_id.id,
                    [this, mergingLine]
                );
                if (others + quant - available > ZERO_QTY_EPSILON) {
                    const soldOut = available <= ZERO_QTY_EPSILON;
                    return {
                        title: soldOut ? _t("Out of Stock") : _t("Not enough stock"),
                        body: soldOut
                            ? _t(
                                  "%s is out of stock and cannot be sold.",
                                  this.product_id.display_name
                              )
                            : _t("Only %(available)s of %(product)s left in stock.", {
                                  available: formatZeroQty(available),
                                  product: this.product_id.display_name,
                              }),
                    };
                }
            }
        }
        return super.setQuantity(...arguments);
    },
});
