from collections import defaultdict

from odoo import fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    restrict_zero_qty = fields.Boolean(
        string='Restrict Zero Quantity',
        help="Mark storable products with no stock as 'Out of Stock' in the POS "
             "and prevent selling more than the quantity available in the POS "
             "source location.",
    )

    def get_zero_qty_stock(self, product_ids):
        """ Quantity the POS may still sell, for the given product variants.

        Called from the POS. Every storable variant of the products' templates
        is included, so the caller also gets correct per-template totals (used
        for the 'Out of Stock' badge on the product grid, which shows templates).

        :param list product_ids: product.product ids
        :return: {'products': {variant_id: qty}, 'templates': {template_id: qty}}
        """
        self.ensure_one()
        result = {'products': {}, 'templates': {}}
        if not product_ids:
            return result

        Product = self.env['product.product'].sudo().with_company(self.company_id)
        products = Product.browse(product_ids).exists()
        products = products.product_tmpl_id.product_variant_ids.filtered('is_storable')
        if not products:
            return result

        location = self.picking_type_id.default_location_src_id
        if location:
            products = products.with_context(location=location.id)

        pending = self._get_zero_qty_pending_qty(products, location)
        templates = defaultdict(float)
        for product in products:
            qty = product.qty_available - pending.get(product.id, 0.0)
            result['products'][product.id] = qty
            templates[product.product_tmpl_id.id] += qty
        result['templates'] = dict(templates)
        return result

    def _get_zero_qty_pending_qty(self, products, location):
        """ Quantities sold in POS orders whose stock moves don't exist yet.

        With 'update stock at closing' the pickings are only created when the
        session closes, so until then `qty_available` doesn't reflect what was
        already sold. Count paid orders of still-open sessions that have no
        picking, taken from the same source location.
        """
        domain = [
            ('product_id', 'in', products.ids),
            ('order_id.state', 'in', ('paid', 'done')),
            ('order_id.session_id.state', '!=', 'closed'),
            ('order_id.picking_ids', '=', False),
        ]
        if location:
            domain.append(
                ('order_id.config_id.picking_type_id.default_location_src_id', 'child_of', location.id)
            )
        groups = self.env['pos.order.line'].sudo()._read_group(domain, ['product_id'], ['qty:sum'])
        return {product.id: qty for product, qty in groups}
