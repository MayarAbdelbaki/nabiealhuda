from odoo import api, fields, models
from odoo.exceptions import ValidationError


class CombinedProductRecipe(models.Model):
    _name = 'combined.product.recipe'
    _description = "Combined Product Recipe"
    _order = 'sequence, id'
    _check_company_auto = True
    _rec_names_search = ['product_tmpl_id', 'product_id']

    sequence = fields.Integer(default=10)
    product_tmpl_id = fields.Many2one(
        'product.template', string="Combined Product", required=True, index=True,
        ondelete='cascade', check_company=True,
        domain="[('is_storable', '=', True)]")
    product_id = fields.Many2one(
        'product.product', string="Variant", index=True, ondelete='cascade', check_company=True,
        domain="[('product_tmpl_id', '=', product_tmpl_id)]",
        help="Leave empty to use this recipe for all the variants of the product.")
    product_variant_count = fields.Integer(related='product_tmpl_id.product_variant_count')
    company_id = fields.Many2one(
        'res.company', string="Company", index=True, default=lambda self: self.env.company)
    line_ids = fields.One2many(
        'combined.product.recipe.line', 'recipe_id', string="Components", copy=True)
    cost = fields.Float(
        string="Components Cost", compute='_compute_cost', digits='Product Price',
        help="Cost of the components needed for one unit, based on their current cost.")
    note = fields.Text(string="Notes")

    @api.depends('product_tmpl_id', 'product_id')
    def _compute_display_name(self):
        for recipe in self:
            recipe.display_name = (recipe.product_id or recipe.product_tmpl_id).display_name or ''

    @api.depends('line_ids.cost')
    def _compute_cost(self):
        for recipe in self:
            recipe.cost = sum(recipe.line_ids.mapped('cost'))

    @api.onchange('product_tmpl_id')
    def _onchange_product_tmpl_id(self):
        if self.product_id.product_tmpl_id != self.product_tmpl_id:
            self.product_id = False

    @api.constrains('product_tmpl_id', 'product_id')
    def _check_variant(self):
        for recipe in self:
            if recipe.product_id and recipe.product_id.product_tmpl_id != recipe.product_tmpl_id:
                raise ValidationError(self.env._(
                    "The variant %(variant)s does not belong to the product %(product)s.",
                    variant=recipe.product_id.display_name,
                    product=recipe.product_tmpl_id.display_name))

    @api.model
    def _find_recipe(self, product, company=None):
        """Return the recipe to use for ``product`` (a variant): a recipe made for this
        variant first, else a recipe made for all the variants of its template."""
        if not product:
            return self.browse()
        company = company or self.env.company
        recipes = self.search([
            ('product_tmpl_id', '=', product.product_tmpl_id.id),
            ('company_id', 'in', [False, company.id]),
        ])
        return (recipes.filtered(lambda r: r.product_id == product)[:1]
                or recipes.filtered(lambda r: not r.product_id)[:1])

    def _get_default_variant(self):
        self.ensure_one()
        return self.product_id or self.product_tmpl_id.product_variant_ids[:1]

    def action_manufacture(self):
        self.ensure_one()
        return self.env['combined.product.production']._get_new_production_action(
            self._get_default_variant())


class CombinedProductRecipeLine(models.Model):
    _name = 'combined.product.recipe.line'
    _description = "Combined Product Recipe Component"
    _order = 'sequence, id'
    _check_company_auto = True

    sequence = fields.Integer(default=10)
    recipe_id = fields.Many2one(
        'combined.product.recipe', string="Recipe", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='recipe_id.company_id', store=True, index=True)
    product_id = fields.Many2one(
        'product.product', string="Component", required=True, check_company=True,
        domain="[('type', '=', 'consu')]")
    product_qty = fields.Float(
        string="Quantity", default=1.0, required=True, digits='Product Unit',
        help="Quantity of this component needed for one unit of the combined product.")
    product_uom_id = fields.Many2one(related='product_id.uom_id', string="Unit")
    cost = fields.Float(string="Cost", compute='_compute_cost', digits='Product Price')

    _qty_positive = models.Constraint(
        'CHECK(product_qty > 0)',
        "The quantity of a component must be positive.",
    )

    @api.depends('product_id', 'product_qty')
    @api.depends_context('company')
    def _compute_cost(self):
        for line in self:
            product = line.product_id.with_company(line.company_id or self.env.company)
            line.cost = product.standard_price * line.product_qty

    @api.constrains('product_id', 'recipe_id')
    def _check_component(self):
        for line in self:
            if line.product_id.product_tmpl_id == line.recipe_id.product_tmpl_id:
                raise ValidationError(self.env._(
                    "A combined product cannot be one of its own components (%s).",
                    line.product_id.display_name))
