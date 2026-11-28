{
    'name': 'Product Last Purchase Price',
    'version': '19.0.1.1.0',
    'category': 'Inventory/Purchase',
    'summary': "Show the last purchase price of products on the product form, purchase orders, stock report and POS",
    'depends': ['purchase', 'stock_account', 'point_of_sale'],
    'data': [
        'views/product_views.xml',
        'views/purchase_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'product_cost_last_purchase/static/src/**/*',
        ],
    },
    'post_init_hook': '_post_init_hook',
    'author': 'Nabie Alhuda',
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
    'auto_install': False,
}
