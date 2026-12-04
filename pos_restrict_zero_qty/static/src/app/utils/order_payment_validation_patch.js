import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import { patch } from "@web/core/utils/patch";

// Covers the payment screen's Validate button and the fast payment buttons,
// which both skip PosStore.pay().
patch(OrderPaymentValidation.prototype, {
    async isOrderValid(isForceValidate) {
        if (!(await this.pos.zeroQtyCheckOrder(this.order))) {
            return false;
        }
        return await super.isOrderValid(...arguments);
    },
});
