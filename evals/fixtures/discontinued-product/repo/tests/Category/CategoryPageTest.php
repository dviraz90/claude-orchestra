<?php

declare(strict_types=1);

namespace Shop\Tests\Category;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Category\CategoryPage;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class CategoryPageTest extends TestCase
{
    public function testShowsOneCategory(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Green mug', 'Garden', 800));

        self::assertSame("Kitchen\nBlue mug, 750 cents\n", $app->get(CategoryPage::class)->print('Kitchen'));
    }
}
