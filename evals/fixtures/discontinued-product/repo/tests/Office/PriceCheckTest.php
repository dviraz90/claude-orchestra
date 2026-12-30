<?php

declare(strict_types=1);

namespace Shop\Tests\Office;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Office\PriceCheck;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class PriceCheckTest extends TestCase
{
    public function testFindsAMissingPrice(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));
        $products->add(new Product('A3', 'Tray', 'Kitchen', 0));

        self::assertSame(['A3'], $app->get(PriceCheck::class)->withoutPrice());
    }
}
