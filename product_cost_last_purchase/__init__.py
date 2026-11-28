from . import models


def _post_init_hook(env):
    env['product.product']._init_last_purchase_price()
