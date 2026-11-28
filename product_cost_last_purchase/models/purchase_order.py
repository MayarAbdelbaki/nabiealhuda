from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def button_approve(self, force=False):
        res = super().button_approve(force=force)
        self.filtered(lambda order: order.state == 'purchase').order_line._update_last_purchase_price()
        return res

    def button_cancel(self):
        confirmed_lines = self.filtered(lambda order: order.state == 'purchase').order_line
        res = super().button_cancel()
        confirmed_lines._update_last_purchase_price()
        return res


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    _LAST_PRICE_FIELDS = frozenset({'product_id', 'price_unit', 'discount', 'product_uom_id', 'tax_ids'})

    product_last_purchase_price = fields.Float(
        string="Last Purchase Price", digits='Product Price',
        compute='_compute_product_last_purchase_price')

    @api.depends('product_id', 'product_id.last_purchase_price', 'product_uom_id', 'currency_id', 'company_id')
    def _compute_product_last_purchase_price(self):
        for line in self:
            company = line.company_id or self.env.company
            product = line.product_id.with_company(company)
            price = product.uom_id._compute_price(
                product.last_purchase_price, line.product_uom_id or product.uom_id) if product else 0.0
            line.product_last_purchase_price = company.currency_id._convert(
                price, line.currency_id or company.currency_id, company, fields.Date.context_today(line))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered(lambda line: line.order_id.state == 'purchase')._update_last_purchase_price()
        return lines

    def write(self, vals):
        if self._LAST_PRICE_FIELDS.isdisjoint(vals):
            return super().write(vals)
        confirmed = self.filtered(lambda line: line.order_id.state == 'purchase')
        previous_products = {(line.company_id, line.product_id) for line in confirmed} \
            if 'product_id' in vals else set()
        res = super().write(vals)
        confirmed._update_last_purchase_price()
        for company, product in previous_products:
            product._update_last_purchase_price(company)
        return res

    def _update_last_purchase_price(self):
        for company, lines in self.filtered('product_id').grouped('company_id').items():
            lines.product_id._update_last_purchase_price(company)
