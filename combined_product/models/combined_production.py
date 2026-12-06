from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class CombinedProductProduction(models.Model):
    _name = 'combined.product.production'
    _description = "Combined Product Manufacturing"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(
        string="Reference", required=True, copy=False, readonly=True, index='trigram',
        default=lambda self: self.env._("New"))
    company_id = fields.Many2one(
        'res.company', string="Company", required=True, index=True,
        default=lambda self: self.env.company)
    product_id = fields.Many2one(
        'product.product', string="Combined Product", required=True, index=True,
        check_company=True, tracking=True,
        domain="[('is_combined_product', '=', True)]")
    product_tmpl_id = fields.Many2one(related='product_id.product_tmpl_id')
    recipe_id = fields.Many2one(
        'combined.product.recipe', string="Recipe", check_company=True,
        compute='_compute_recipe_id', store=True, readonly=False, precompute=True,
        domain="[('product_tmpl_id', '=', product_tmpl_id), '|', ('product_id', '=', False), ('product_id', '=', product_id)]")
    product_qty = fields.Float(
        string="Quantity", required=True, default=1.0, digits='Product Unit', tracking=True)
    product_uom_id = fields.Many2one(related='product_id.uom_id', string="Unit")
    location_id = fields.Many2one(
        'stock.location', string="Location", required=True, check_company=True,
        compute='_compute_location_id', store=True, readonly=False, precompute=True,
        domain="[('usage', '=', 'internal')]",
        help="The components are taken from this location and the combined product is added to it.")
    date = fields.Datetime(
        string="Date", required=True, copy=False, default=fields.Datetime.now,
        help="Date on which the combined product was manufactured.")
    state = fields.Selection([
        ('draft', "Draft"),
        ('done', "Done"),
        ('cancel', "Cancelled"),
    ], string="Status", required=True, default='draft', copy=False, index=True, tracking=True)
    line_ids = fields.One2many(
        'combined.product.production.line', 'production_id', string="Components", copy=False,
        compute='_compute_line_ids', store=True, readonly=False, precompute=True)
    move_ids = fields.One2many(
        'stock.move', 'combined_production_id', string="Stock Moves", readonly=True)
    move_count = fields.Integer(string="Stock Moves Count", compute='_compute_move_count')
    cost = fields.Float(
        string="Cost", digits='Product Price', copy=False,
        compute='_compute_cost', store=True, readonly=False,
        help="Total cost of the consumed components. Estimated until the order is done.")
    has_shortage = fields.Boolean(compute='_compute_has_shortage')
    note = fields.Text(string="Notes")

    _qty_positive = models.Constraint(
        'CHECK(product_qty > 0)',
        "The quantity to manufacture must be positive.",
    )

    # ------------------------------------------------------------------
    # Compute methods
    # ------------------------------------------------------------------

    @api.depends('product_id', 'company_id')
    def _compute_recipe_id(self):
        Recipe = self.env['combined.product.recipe']
        for production in self:
            if production.state != 'draft':
                continue
            production.recipe_id = Recipe._find_recipe(production.product_id, production.company_id)

    @api.depends('company_id')
    def _compute_location_id(self):
        for production in self:
            if production.location_id.company_id != production.company_id:
                warehouse = self.env['stock.warehouse'].search(
                    [('company_id', '=', production.company_id.id)], limit=1)
                production.location_id = warehouse.lot_stock_id

    @api.depends('recipe_id')
    def _compute_line_ids(self):
        for production in self:
            if production.state != 'draft':
                continue
            commands = [Command.clear()]
            for line in production.recipe_id.line_ids:
                commands.append(Command.create({
                    'product_id': line.product_id.id,
                    'quantity_per_unit': line.product_qty,
                }))
            production.line_ids = commands

    @api.depends('move_ids')
    def _compute_move_count(self):
        for production in self:
            production.move_count = len(production.move_ids)

    @api.depends('state', 'company_id', 'line_ids.product_id', 'line_ids.quantity')
    def _compute_cost(self):
        for production in self:
            if production.state != 'draft':
                continue
            production.cost = sum(
                line.product_id.with_company(production.company_id).standard_price * line.quantity
                for line in production.line_ids)

    @api.depends('line_ids.has_shortage')
    def _compute_has_shortage(self):
        for production in self:
            production.has_shortage = any(production.line_ids.mapped('has_shortage'))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == self.env._("New"):
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code(
                    'combined.product.production') or self.env._("New")
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(production.state == 'done' or production.move_ids for production in self):
            raise UserError(self.env._(
                "You cannot delete a manufacturing order that has moved stock. Unbuild it instead."))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    @api.model
    def _get_new_production_action(self, product):
        """Action opening a new manufacturing order for the given combined product."""
        context = {'default_product_id': product.id} if product else {}
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Manufacture"),
            'res_model': 'combined.product.production',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
            'context': context,
        }

    def action_produce(self):
        for production in self:
            production._check_can_produce()
        for production in self:
            production._produce()
        return True

    def action_unbuild(self):
        for production in self:
            production._check_can_unbuild()
        for production in self:
            production._unbuild()
        return True

    def action_cancel(self):
        if any(production.state != 'draft' for production in self):
            raise UserError(self.env._("Only draft manufacturing orders can be cancelled."))
        self.write({'state': 'cancel'})
        return True

    def action_draft(self):
        if any(production.state != 'cancel' or production.move_ids for production in self):
            raise UserError(self.env._(
                "Only cancelled manufacturing orders that did not move stock can be set back to draft."))
        self.write({'state': 'draft'})
        return True

    def action_view_stock_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Stock Moves"),
            'res_model': 'stock.move',
            'view_mode': 'list,form',
            'domain': [('combined_production_id', '=', self.id)],
            'context': {'create': False},
        }

    # ------------------------------------------------------------------
    # Business logic
    # ------------------------------------------------------------------

    def _get_production_location(self):
        self.ensure_one()
        location = self.product_id.with_company(self.company_id).property_stock_production
        if not location:
            raise UserError(self.env._(
                "No production location is defined for the company %s.", self.company_id.display_name))
        return location

    def _check_can_produce(self):
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(self.env._("%s is not a draft manufacturing order.", self.name))
        if not self.product_id.is_storable:
            raise UserError(self.env._(
                "The combined product %s must track its inventory.", self.product_id.display_name))
        if not self.line_ids:
            raise UserError(self.env._(
                "Add the components of %s before manufacturing it.", self.product_id.display_name))
        products = self.product_id | self.line_ids.product_id
        tracked = products.filtered(lambda p: p.tracking != 'none')
        if tracked:
            raise UserError(self.env._(
                "Products tracked by lots or serial numbers are not supported: %s",
                ", ".join(tracked.mapped('display_name'))))
        if self.product_id in self.line_ids.product_id:
            raise UserError(self.env._(
                "A combined product cannot be one of its own components (%s).",
                self.product_id.display_name))
        if any(line.product_uom_id.compare(line.quantity, 0) <= 0 for line in self.line_ids):
            raise UserError(self.env._("The quantity of every component must be positive."))

        needed = defaultdict(float)
        for line in self.line_ids.filtered('is_storable'):
            needed[line.product_id] += line.quantity
        shortages = []
        for product, quantity in needed.items():
            available = product.with_context(location=self.location_id.id).qty_available
            if product.uom_id.compare(quantity, available) > 0:
                shortages.append(self.env._(
                    "- %(product)s: needed %(needed)s %(unit)s, available %(available)s",
                    product=product.display_name, needed=quantity,
                    unit=product.uom_id.name, available=available))
        if shortages:
            raise UserError(self.env._(
                "Not enough stock in %(location)s to manufacture %(product)s:\n%(shortages)s",
                location=self.location_id.display_name,
                product=self.product_id.display_name,
                shortages="\n".join(shortages)))

    def _check_can_unbuild(self):
        self.ensure_one()
        if self.state != 'done':
            raise UserError(self.env._("Only done manufacturing orders can be unbuilt."))
        available = self.product_id.with_context(location=self.location_id.id).qty_available
        if self.product_uom_id.compare(self.product_qty, available) > 0:
            raise UserError(self.env._(
                "Not enough %(product)s in %(location)s to unbuild: needed %(needed)s, available %(available)s.",
                product=self.product_id.display_name,
                location=self.location_id.display_name,
                needed=self.product_qty, available=available))

    def _prepare_move_vals(self, product, quantity, location, location_dest, uom=None, price_unit=0.0):
        self.ensure_one()
        return {
            'product_id': product.id,
            'product_uom_qty': quantity,
            'product_uom': (uom or product.uom_id).id,
            'location_id': location.id,
            'location_dest_id': location_dest.id,
            'company_id': self.company_id.id,
            'origin': self.name,
            'combined_production_id': self.id,
            'procure_method': 'make_to_stock',
            'price_unit': price_unit,
        }

    @api.model
    def _process_moves(self, moves):
        """Confirm the moves and validate them for their full quantity."""
        moves._action_confirm(merge=False)
        moves._action_assign()
        for move in moves:
            if move.product_uom.compare(move.quantity, move.product_uom_qty) != 0:
                move.quantity = move.product_uom_qty
        moves.picked = True
        moves._action_done()

    @api.model
    def _get_moves_cost(self, moves):
        cost = 0.0
        for move in moves:
            if move.value:
                cost += move.value
            else:
                cost += move.product_id.with_company(move.company_id).standard_price * move.product_qty
        return cost

    def _produce(self):
        self.ensure_one()
        production_location = self._get_production_location()
        StockMove = self.env['stock.move']

        component_moves = StockMove.create([
            self._prepare_move_vals(line.product_id, line.quantity, self.location_id, production_location)
            for line in self.line_ids
        ])
        self._process_moves(component_moves)

        cost = self._get_moves_cost(component_moves)
        finished_move = StockMove.create(self._prepare_move_vals(
            self.product_id, self.product_qty, production_location, self.location_id,
            price_unit=cost / self.product_qty))
        self._process_moves(finished_move)

        self.write({'state': 'done', 'date': fields.Datetime.now(), 'cost': cost})
        self.message_post(body=self.env._(
            "%(quantity)s %(unit)s of %(product)s manufactured.",
            quantity=self.product_qty, unit=self.product_uom_id.name,
            product=self.product_id.display_name))

    def _unbuild(self):
        self.ensure_one()
        StockMove = self.env['stock.move']
        done_moves = self.move_ids.filtered(lambda m: m.state == 'done')
        out_vals, in_vals = [], []
        for move in done_moves:
            vals = self._prepare_move_vals(
                move.product_id, move.quantity, move.location_dest_id, move.location_id,
                uom=move.product_uom)
            if move.location_id.usage == 'production':
                # the combined product leaves the stock
                out_vals.append(vals)
            else:
                # the component comes back at the cost it was consumed
                vals['price_unit'] = self._get_moves_cost(move) / move.product_qty if move.product_qty else 0.0
                in_vals.append(vals)

        # the combined product must leave the stock before the components come back
        self._process_moves(StockMove.create(out_vals))
        self._process_moves(StockMove.create(in_vals))

        self.write({'state': 'cancel'})
        self.message_post(body=self.env._(
            "Unbuilt: the components were returned to stock and %(quantity)s %(unit)s of %(product)s removed.",
            quantity=self.product_qty, unit=self.product_uom_id.name,
            product=self.product_id.display_name))


class CombinedProductProductionLine(models.Model):
    _name = 'combined.product.production.line'
    _description = "Combined Product Manufacturing Component"
    _order = 'id'
    _check_company_auto = True

    production_id = fields.Many2one(
        'combined.product.production', string="Manufacturing Order", required=True, index=True,
        ondelete='cascade')
    company_id = fields.Many2one(related='production_id.company_id', store=True, index=True)
    state = fields.Selection(related='production_id.state')
    product_id = fields.Many2one(
        'product.product', string="Component", required=True, check_company=True,
        domain="[('type', '=', 'consu')]")
    is_storable = fields.Boolean(related='product_id.is_storable')
    quantity_per_unit = fields.Float(
        string="Quantity per Unit", default=1.0, digits='Product Unit')
    quantity = fields.Float(
        string="Quantity to Consume", digits='Product Unit',
        compute='_compute_quantity', store=True, readonly=False, precompute=True)
    product_uom_id = fields.Many2one(related='product_id.uom_id', string="Unit")
    available_qty = fields.Float(
        string="Available", digits='Product Unit', compute='_compute_available_qty')
    has_shortage = fields.Boolean(compute='_compute_available_qty')

    @api.depends('quantity_per_unit', 'production_id.product_qty')
    def _compute_quantity(self):
        for line in self:
            quantity = line.quantity_per_unit * line.production_id.product_qty
            line.quantity = line.product_uom_id.round(quantity) if line.product_uom_id else quantity

    @api.depends('product_id', 'quantity', 'production_id.location_id', 'production_id.state')
    def _compute_available_qty(self):
        for line in self:
            location = line.production_id.location_id
            if not line.product_id or not location:
                line.available_qty = 0.0
                line.has_shortage = False
                continue
            line.available_qty = line.product_id.with_context(location=location.id).qty_available
            line.has_shortage = (
                line.state == 'draft' and line.is_storable
                and line.product_id.uom_id.compare(line.quantity, line.available_qty) > 0)
