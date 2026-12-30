<?php

declare(strict_types=1);

namespace Shop\Tests\Stock;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Product\Product;
use Shop\Product\ProductList;
use Shop\Stock\CountSheet;

final class CountSheetTest extends TestCase
{
    public function testHasALineForEachProduct(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));

        self::assertSame("A1 Blue mug: ____\nA2 Oak bench: ____\n", $app->get(CountSheet::class)->print());
    }
}
