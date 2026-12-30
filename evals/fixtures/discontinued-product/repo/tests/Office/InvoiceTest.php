<?php

declare(strict_types=1);

namespace Shop\Tests\Office;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Office\Invoice;
use Shop\Order\OrderList;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class InvoiceTest extends TestCase
{
    public function testAddsThePrices(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertSame(8750, $app->get(Invoice::class)->totalCents(17));
    }
}
