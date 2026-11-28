from odoo import _, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare, float_round


class ProductProduct(models.Model):
    _inherit = 'product.product'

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

    def _get_last_purchase_cost(self, line):
        order = line.order_id
        company = order.company_id
        price = order.currency_id._convert(
            line._get_gross_price_unit(), company.currency_id, company,
            fields.Date.to_date(order.date_approve or order.date_order) or fields.Date.context_today(self),
            round=False)
        return float_round(price, precision_digits=self.env['decimal.precision'].precision_get('Product Price'))

    def _update_cost_from_last_purchase(self, company):
        precision = self.env['decimal.precision'].precision_get('Product Price')
        changed = {}
        recalculated = 0
        for product in self.sudo().with_company(company):
            if product.cost_method != 'standard':
                continue
            line = product._get_last_purchase_line(company)
            if not line:
                continue
            recalculated += 1
            old_cost = product.standard_price
            cost = product._get_last_purchase_cost(line)
            if float_compare(cost, old_cost, precision_digits=precision):
                product.standard_price = cost
                changed[product] = (old_cost, cost)
        return changed, recalculated

    def action_recalculate_last_purchase_cost(self):
        if not self.env.user.has_group('stock.group_stock_manager'):
            raise AccessError(_("Only inventory administrators can recalculate the cost of products."))
        changed, recalculated = self._update_cost_from_last_purchase(self.env.company)

        if len(changed) == 1:
            product, (old_cost, new_cost) = next(iter(changed.items()))
            message = _("%(product)s: cost changed from %(old)s to %(new)s.",
                        product=product.display_name, old=old_cost, new=new_cost)
        else:
            message = _("Cost changed for %(count)s product(s).", count=len(changed))
        unchanged = recalculated - len(changed)
        if unchanged:
            message += ' ' + _("%(count)s product(s) already had the right cost.", count=unchanged)
        skipped = len(self) - recalculated
        if skipped:
            message += ' ' + _("%(count)s product(s) have no confirmed purchase order (or do not use the "
                               "Standard cost method) and keep their cost.", count=skipped)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Recalculate Cost"),
                'message': message,
                'type': 'success' if changed else 'info',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_recalculate_last_purchase_cost(self):
        return self.product_variant_ids.action_recalculate_last_purchase_cost()
