<?php

declare(strict_types=1);

namespace Shop\Tests\Product;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Product\PriceChange;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class PriceChangeTest extends TestCase
{
    public function testKeepsTheRest(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));
        $app->get(PriceChange::class)->change('A1', 700);

        self::assertSame(700, $products->get('A1')->priceCents);
        self::assertSame('Blue mug', $products->get('A1')->name);
    }
}
