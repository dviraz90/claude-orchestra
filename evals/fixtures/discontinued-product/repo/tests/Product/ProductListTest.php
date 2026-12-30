<?php

declare(strict_types=1);

namespace Shop\Tests\Product;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class ProductListTest extends TestCase
{
    public function testMarksAProductAsDiscontinued(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Green mug', 'Garden', 800));
        $products->discontinue('A1');

        self::assertTrue($products->get('A1')->discontinued);
        self::assertFalse($products->get('A2')->discontinued);
    }
}
