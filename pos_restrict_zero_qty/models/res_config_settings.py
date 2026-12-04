from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_restrict_zero_qty = fields.Boolean(related='pos_config_id.restrict_zero_qty', readonly=False)
