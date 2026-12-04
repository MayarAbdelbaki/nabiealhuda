{
    'name': 'POS Restrict Zero Quantity',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': "Show out-of-stock products in the POS and block selling more than the available quantity",
    'description': """
POS Restrict Zero Quantity
==========================

When *Restrict Zero Quantity* is enabled on a Point of Sale
(*Point of Sale > Configuration > Settings > Inventory*):

* Storable products with no stock left in the POS source location get an
  **Out of Stock** badge on their product card.
* Such products cannot be added to the order, and a line's quantity cannot be
  raised above what is available.
* The stock is re-checked against the server before going to the payment
  screen and again when the order is validated, so a product sold out from
  another register in the meantime is still caught.

The available quantity is the on-hand quantity of the POS source location,
minus what was already sold in still-open POS sessions whose stock moves have
not been created yet (*update stock at closing* mode).

Refund lines (negative quantity) are never restricted, and neither are
services or non-storable goods.
""",
    'depends': ['point_of_sale', 'stock'],
    'data': [
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_restrict_zero_qty/static/src/**/*',
        ],
    },
    'author': 'Nabie Alhuda',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
