<?php

declare(strict_types=1);

namespace Shop\Tests\Order;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Order\OrderList;
use Shop\Order\ReturnSlip;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class ReturnSlipTest extends TestCase
{
    public function testNamesTheProducts(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertSame("Return of order 17\nWhat do you send back? Blue mug / Oak bench\n", $app->get(ReturnSlip::class)->print(17));
    }
}
