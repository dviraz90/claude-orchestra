<?php

declare(strict_types=1);

namespace Shop\Tests\Office;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Office\CategoryCount;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class CategoryCountTest extends TestCase
{
    public function testCountsPerCategory(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));

        self::assertSame(['Kitchen' => 1, 'Garden' => 1], $app->get(CategoryCount::class)->count());
    }
}
