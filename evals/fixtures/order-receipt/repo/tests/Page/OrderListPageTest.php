<?php

declare(strict_types=1);

namespace Shop\Tests\Page;

use PHPUnit\Framework\TestCase;
use Shop\Http\Request;
use Shop\Order\Order;
use Shop\Order\OrderRepository;
use Shop\Page\OrderListPage;

final class OrderListPageTest extends TestCase
{
    public function testListsTheOrders(): void
    {
        $orders = new OrderRepository(new Order(17, 1, 'Main Street 1', 1250), new Order(19, 1, 'Main Street 1', 900));
        $response = (new OrderListPage($orders))->show(new Request(1));

        self::assertSame(200, $response->status);
        self::assertSame("Order 17\nOrder 19\n", $response->body);
    }
}
