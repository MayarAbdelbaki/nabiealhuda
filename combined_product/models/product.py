from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    combined_recipe_ids = fields.One2many(
        'combined.product.recipe', 'product_tmpl_id', string="Combined Product Recipes")
    is_combined_product = fields.Boolean(
        string="Is a Combined Product", compute='_compute_is_combined_product', store=True)
    combined_recipe_count = fields.Integer(
        string="Recipes", compute='_compute_combined_recipe_count', compute_sudo=True)

    @api.depends('combined_recipe_ids')
    def _compute_is_combined_product(self):
        for template in self:
            template.is_combined_product = bool(template.combined_recipe_ids)

    def _compute_combined_recipe_count(self):
        counts = dict(self.env['combined.product.recipe']._read_group(
            [('product_tmpl_id', 'in', self.ids)], ['product_tmpl_id'], ['__count']))
        for template in self:
            template.combined_recipe_count = counts.get(template, 0)

    def action_open_combined_recipes(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'combined_product.action_combined_product_recipe')
        action['domain'] = [('product_tmpl_id', '=', self.id)]
        action['context'] = {'default_product_tmpl_id': self.id}
        return action

    def action_combined_manufacture(self):
        self.ensure_one()
        variant = self.product_variant_ids.filtered('is_combined_product')[:1]
        return self.env['combined.product.production']._get_new_production_action(variant)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    is_combined_product = fields.Boolean(
        string="Is a Combined Product", compute='_compute_is_combined_product', store=True)
    combined_recipe_count = fields.Integer(
        string="Recipes", compute='_compute_combined_recipe_count', compute_sudo=True)

    @api.depends('product_tmpl_id.combined_recipe_ids.product_id')
    def _compute_is_combined_product(self):
        for product in self:
            product.is_combined_product = any(
                not recipe.product_id or recipe.product_id == product
                for recipe in product.product_tmpl_id.combined_recipe_ids)

    def _compute_combined_recipe_count(self):
        for product in self:
            product.combined_recipe_count = self.env['combined.product.recipe'].search_count([
                ('product_tmpl_id', '=', product.product_tmpl_id.id),
                '|', ('product_id', '=', False), ('product_id', '=', product.id),
            ])

    def action_open_combined_recipes(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'combined_product.action_combined_product_recipe')
        action['domain'] = [
            ('product_tmpl_id', '=', self.product_tmpl_id.id),
            '|', ('product_id', '=', False), ('product_id', '=', self.id),
        ]
        action['context'] = {
            'default_product_tmpl_id': self.product_tmpl_id.id,
            'default_product_id': self.id,
        }
        return action

    def action_combined_manufacture(self):
        self.ensure_one()
        return self.env['combined.product.production']._get_new_production_action(self)
