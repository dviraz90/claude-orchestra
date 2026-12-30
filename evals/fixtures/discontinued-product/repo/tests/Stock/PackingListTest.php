<?php

declare(strict_types=1);

namespace Shop\Tests\Stock;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Order\OrderList;
use Shop\Product\Product;
use Shop\Product\ProductList;
use Shop\Stock\PackingList;

final class PackingListTest extends TestCase
{
    public function testListsTheOrder(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertSame("Pack for order 17\n[ ] Blue mug\n[ ] Oak bench\n", $app->get(PackingList::class)->print(17));
    }
}
