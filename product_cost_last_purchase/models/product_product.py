from collections import defaultdict

from odoo import api, fields, models
from odoo.tools import float_compare, float_round


class ProductProduct(models.Model):
    _inherit = 'product.product'

    last_purchase_price = fields.Float(
        string="Last Purchase Price", digits='Product Price',
        company_dependent=True, readonly=True, copy=False)

    def _get_last_purchase_line(self, company):
        self.ensure_one()

        def is_priced(line):
            return line.product_id == self and line.price_unit > 0 and line.discount < 100

        order = self.env['purchase.order'].search([
            ('company_id', '=', company.id),
            ('state', '=', 'purchase'),
            ('order_line', 'any', [
                ('product_id', '=', self.id),
                ('price_unit', '>', 0),
                ('discount', '<', 100),
            ]),
        ], order='date_approve desc nulls last, id desc', limit=1)
        return order.order_line.filtered(is_priced)[-1:]

    def _get_last_purchase_price(self, line):
        order = line.order_id
        company = order.company_id
        price = order.currency_id._convert(
            line._get_gross_price_unit(), company.currency_id, company,
            fields.Date.to_date(order.date_approve or order.date_order) or fields.Date.context_today(self),
            round=False)
        return float_round(price, precision_digits=self.env['decimal.precision'].precision_get('Product Price'))

    def _update_last_purchase_price(self, company):
        precision = self.env['decimal.precision'].precision_get('Product Price')
        for product in self.sudo().with_company(company):
            line = product._get_last_purchase_line(company)
            price = product._get_last_purchase_price(line) if line else 0.0
            if float_compare(price, product.last_purchase_price, precision_digits=precision):
                product.last_purchase_price = price

    @api.model
    def _init_last_purchase_price(self):
        products_by_company = defaultdict(lambda: self.env['product.product'])
        for company, product in self.env['purchase.order.line'].sudo()._read_group(
                [('order_id.state', '=', 'purchase'), ('product_id', '!=', False)],
                ['company_id', 'product_id']):
            products_by_company[company] |= product
        for company, products in products_by_company.items():
            products._update_last_purchase_price(company)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    last_purchase_price = fields.Float(
        string="Last Purchase Price", digits='Product Price',
        compute='_compute_last_purchase_price')

    @api.depends_context('company')
    @api.depends('product_variant_ids.last_purchase_price')
    def _compute_last_purchase_price(self):
        self._compute_template_field_from_variant_field('last_purchase_price', default=0.0)

    def get_product_info_pos(self, price, quantity, pos_config_id, product_variant_id=False):
        res = super().get_product_info_pos(price, quantity, pos_config_id, product_variant_id)
        config = self.env['pos.config'].browse(pos_config_id)
        product = self.env['product.product'].browse(product_variant_id) if product_variant_id \
            else self.product_variant_id
        res['last_purchase_price'] = product.with_company(config.company_id).last_purchase_price
        return res
