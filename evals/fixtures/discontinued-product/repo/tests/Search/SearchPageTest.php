<?php

declare(strict_types=1);

namespace Shop\Tests\Search;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Product\Product;
use Shop\Product\ProductList;
use Shop\Search\SearchPage;

final class SearchPageTest extends TestCase
{
    public function testFindsByName(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Green mug', 'Garden', 800));

        self::assertSame("Blue mug in Kitchen\nGreen mug in Garden\n", $app->get(SearchPage::class)->print('mug'));
        self::assertSame("Nothing found.\n", $app->get(SearchPage::class)->print('tray'));
    }
}
