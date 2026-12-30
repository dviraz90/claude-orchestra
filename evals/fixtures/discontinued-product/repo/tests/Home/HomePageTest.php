<?php

declare(strict_types=1);

namespace Shop\Tests\Home;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Home\HomePage;
use Shop\Home\Window;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class HomePageTest extends TestCase
{
    public function testShowsTheWindow(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Green mug', 'Garden', 800));
        $app->get(Window::class)->show($products->get('A2'));

        self::assertSame("Welcome!\n* Green mug, now 800 cents\n", $app->get(HomePage::class)->print());
    }
}
