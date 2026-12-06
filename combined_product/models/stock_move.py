from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    combined_production_id = fields.Many2one(
        'combined.product.production', string="Combined Product Manufacturing",
        index='btree_not_null', readonly=True, copy=False, check_company=True)

    @api.depends('combined_production_id.name')
    def _compute_reference(self):
        combined_moves = self.filtered('combined_production_id')
        for move in combined_moves:
            move.reference = move.combined_production_id.name
        super(StockMove, self - combined_moves)._compute_reference()

    def _get_value_from_production(self, quantity, at_date=None):
        self.ensure_one()
        if not self.combined_production_id:
            return super()._get_value_from_production(quantity, at_date)
        value = quantity * self.price_unit
        return {
            'value': value,
            'quantity': quantity,
            'description': self.env._(
                "%(value)s for %(quantity)s %(unit)s from %(production)s",
                value=self.company_currency_id.format(value), quantity=quantity,
                unit=self.product_id.uom_id.name,
                production=self.combined_production_id.display_name),
        }
