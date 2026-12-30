<?php

declare(strict_types=1);

namespace Shop\Tests\Order;

use PHPUnit\Framework\TestCase;
use Shop\App;
use Shop\Order\OrderList;
use Shop\Order\OrderMail;

final class OrderMailTest extends TestCase
{
    public function testCountsTheProducts(): void
    {
        $app = new App();
        $app->get(OrderList::class)->add(17, ['A1', 'A2']);

        self::assertSame("Thank you! We got order 17 with 2 products.\n", $app->get(OrderMail::class)->print(17));
    }
}
