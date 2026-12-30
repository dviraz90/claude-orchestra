<?php

declare(strict_types=1);

namespace Shop\Tests\Office;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Office\AccountantExport;
use Shop\Product\Product;
use Shop\Product\ProductList;

final class AccountantExportTest extends TestCase
{
    public function testHasALineForEachProduct(): void
    {
        $app = new App();
        $products = $app->get(ProductList::class);
        $products->add(new Product('A1', 'Blue mug', 'Kitchen', 750));
        $products->add(new Product('A2', 'Oak bench', 'Garden', 8000));

        self::assertSame("number;name;price\nA1;Blue mug;750\nA2;Oak bench;8000\n", $app->get(AccountantExport::class)->csv());
    }
}
