<?php

declare(strict_types=1);

namespace Shop\Tests\Page;

use PHPUnit\Framework\TestCase;
use Shop\Http\Request;
use Shop\Order\Order;
use Shop\Order\OrderRepository;
use Shop\Page\ReceiptPage;

final class ReceiptPageTest extends TestCase
{
    public function testReceipt(): void
    {
        $page = new ReceiptPage(new OrderRepository(new Order(17, 1, 'Main Street 1', 1250)));

        self::assertSame("Receipt 17\nMain Street 1\nTotal: 12.50\n", $page->show(new Request(1, ['order' => '17']))->body);
        self::assertSame(404, $page->show(new Request(1, ['order' => '99']))->status);
        self::assertSame(400, $page->show(new Request(1))->status);
    }
}
