<?php

declare(strict_types=1);

namespace Shop\Tests\Cart;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Cart\CartPage;
use Shop\Order\OrderList;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class CartPageTest extends TestCase
{
    public function testShowsWhatGoesWellWithIt(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Green mug', 'Garden', 800));
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertSame("In your cart: Blue mug\nGoes well with it: Green mug\n", $app->get(CartPage::class)->print('A1'));
    }
}
