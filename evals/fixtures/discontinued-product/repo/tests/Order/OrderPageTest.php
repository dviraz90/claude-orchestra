<?php

declare(strict_types=1);

namespace Shop\Tests\Order;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Order\OrderList;
use Shop\Order\OrderPage;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class OrderPageTest extends TestCase
{
    public function testShowsTheProducts(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Green mug', 'Garden', 800));
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertSame("Order 17\nBlue mug, 750 cents\nGreen mug, 800 cents\n", $app->get(OrderPage::class)->print(17));
    }
}
