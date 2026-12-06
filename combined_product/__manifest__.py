{
    'name': 'Combined Product',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': "Build a combined product from other products and deduct the components from stock",
    'description': """
Combined Products
=================
A simple alternative to the Manufacturing app:

* Define the components of a combined product (variants supported).
* Manufacture a quantity of the combined product: each component is deducted
  from stock and the combined product is added to stock.
* Unbuild a manufacturing order to return the components to stock.
""",
    'depends': ['stock_account'],
    'data': [
        'security/ir.model.access.csv',
        'security/combined_product_security.xml',
        'data/ir_sequence_data.xml',
        'views/combined_recipe_views.xml',
        'views/combined_production_views.xml',
        'views/product_views.xml',
        'views/menus.xml',
    ],
    'author': 'Nabie Alhuda',
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}
