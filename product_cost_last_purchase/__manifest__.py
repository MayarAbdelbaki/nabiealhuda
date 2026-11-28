{
    'name': 'Product Cost = Last Purchase Price',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Purchase',
    'summary': "Set the product cost to its last purchase price when a purchase order is confirmed",
    'depends': ['purchase', 'stock_account'],
    'data': [
        'data/product_cost_actions.xml',
    ],
    'author': 'Nabie Alhuda',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
