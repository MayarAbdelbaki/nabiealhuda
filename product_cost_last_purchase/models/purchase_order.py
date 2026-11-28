from odoo import api, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def button_approve(self, force=False):
        res = super().button_approve(force=force)
        self.filtered(lambda order: order.state == 'purchase').order_line._update_product_cost()
        return res

    def button_cancel(self):
        confirmed_lines = self.filtered(lambda order: order.state == 'purchase').order_line
        res = super().button_cancel()
        confirmed_lines._update_product_cost()
        return res


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    _COST_FIELDS = frozenset({'product_id', 'price_unit', 'discount', 'product_uom_id', 'tax_ids'})

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered(lambda line: line.order_id.state == 'purchase')._update_product_cost()
        return lines

    def write(self, vals):
        if self._COST_FIELDS.isdisjoint(vals):
            return super().write(vals)
        confirmed = self.filtered(lambda line: line.order_id.state == 'purchase')
        previous_products = {(line.company_id, line.product_id) for line in confirmed} \
            if 'product_id' in vals else set()
        res = super().write(vals)
        confirmed._update_product_cost()
        for company, product in previous_products:
            product._update_cost_from_last_purchase(company)
        return res

    def _update_product_cost(self):
        for company, lines in self.filtered('product_id').grouped('company_id').items():
            lines.product_id._update_cost_from_last_purchase(company)
