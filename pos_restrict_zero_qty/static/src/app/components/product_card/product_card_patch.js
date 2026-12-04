import { useState } from "@odoo/owl";
import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { patch } from "@web/core/utils/patch";
import {
    ZERO_QTY_EPSILON,
    getVariantIds,
    getZeroQtyAvailable,
    isZeroQtyTracked,
    requestZeroQtyStock,
    zeroQtyStock,
} from "@pos_restrict_zero_qty/app/utils/zero_qty_stock";

patch(ProductCard.prototype, {
    setup() {
        super.setup(...arguments);
        this.zeroQtyStock = useState(zeroQtyStock);
    },

    get isZeroQtyOutOfStock() {
        const product = this.props.product;
        if (!this.env.services.pos?.config?.restrict_zero_qty || !isZeroQtyTracked(product)) {
            return false;
        }
        const available = getZeroQtyAvailable(product, this.zeroQtyStock);
        if (available === undefined) {
            // First time this product is shown: fetch its stock (batched).
            requestZeroQtyStock(getVariantIds(product));
            return false;
        }
        return available <= ZERO_QTY_EPSILON;
    },
});
