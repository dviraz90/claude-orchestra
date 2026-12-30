<?php

declare(strict_types=1);

namespace Shop\Tests\Office;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Office\OrderSize;
use Shop\Order\OrderList;

final class OrderSizeTest extends TestCase
{
    public function testASmallOrderGoesByPost(): void
    {
        $app = new App();
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertFalse($app->get(OrderSize::class)->isLarge(17));
    }
}
