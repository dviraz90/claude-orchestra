<?php

declare(strict_types=1);

namespace Shop\Tests\Stock;

use PHPUnit\Framework\TestCase;
use Shop\Product\Product;
use Shop\Stock\ShelfLabel;

final class ShelfLabelTest extends TestCase
{
    public function testShowsNumberAndName(): void
    {
        self::assertSame("A1\nBLUE MUG\n", (new ShelfLabel())->print(new Product('A1', 'Blue mug', 'Kitchen', 750)));
    }
}
